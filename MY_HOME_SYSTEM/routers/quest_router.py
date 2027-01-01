# MY_HOME_SYSTEM/routers/quest_router.py
from fastapi import APIRouter, HTTPException, File, UploadFile
from typing import Dict, Any, Optional
import os
import sys

import config
from core import sound_manager
from core.logger import setup_logging

# 分離したモジュールをインポート
from models.quest import (
    SyncResponse, CompleteResponse, CancelResponse, PurchaseResponse, UseItemResponse,
    QuestAction, ApproveAction, HistoryAction, RewardAction,
    UpdateUserAction, SoundTestRequest, UseItemAction, ResetUserAction, ResetUserResponse,
    SyncMasterAction, GameDataResponse, GearDrawResponse, GearStateResponse
)
from services import switchbot_service
from services.quest.gear_service import draw_special_gear, exchange_medal_for_draw, get_gear_state
from services.quest_service import (
    game_system, quest_service, approval_service, shop_service, user_service, inventory_service,
    ImageTooLargeError, InvalidImageError,
)

# プロジェクトルート解決（念のため維持）
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

router = APIRouter()
logger = setup_logging("quest_router")

# ==========================================
# API Endpoints (Controller)
# ==========================================

# Issue #739 (AUDIT-009): sync_master / seed はどちらもマスタの DELETE を伴う
# 破壊的な管理操作なので、admin/reset_user と同じ admin_id + role_adult の
# 認可を要求する(判定はサービス層の GameSystem.sync_master_data_as_admin)。
@router.post("/sync_master", response_model=SyncResponse)
def sync_master_data(action: SyncMasterAction):
    return game_system.sync_master_data_as_admin(action.admin_id)

# Issue #752 (AUDIT-023): 唯一 response_model の無いエンドポイントだったため、
# OpenAPI にレスポンス形状が出ておらず、フロントエンド(手書き Zod / TS interface)
# との乖離を検知する手段がサーバー側に一切無かった。GameDataResponse は
# get_all_view_data が現在返している形をそのまま写したもので、返却フィールドは
# 1つも減らしていない(詳細は models/quest.py の View Models セクション)。
@router.get("/data", response_model=GameDataResponse)
def get_all_data(viewer_user_id: Optional[str] = None) -> Dict[str, Any]:
    try:
        return game_system.get_all_view_data(viewer_user_id)
    except HTTPException:
        # #409: 以前は HTTPException まで 500 に潰していた
        raise
    except Exception:
        # #409: logger.error(f"{e}") ではスタックトレースが失われ原因調査ができなかった
        logger.exception("Data Fetch Error")
        raise HTTPException(status_code=500, detail="Failed to fetch data")

@router.post("/complete", response_model=CompleteResponse)
def complete_quest(action: QuestAction):
    return quest_service.process_complete_quest(action.user_id, action.quest_id)

@router.post("/approve", response_model=CompleteResponse)
def approve_quest(action: ApproveAction):
    return approval_service.process_approve_quest(action.approver_id, action.history_id)

@router.post("/reject", response_model=CancelResponse)
def reject_quest(action: ApproveAction):
    return approval_service.process_reject_quest(action.approver_id, action.history_id, action.reason)

@router.post("/quest/cancel", response_model=CancelResponse)
def cancel_quest(action: HistoryAction):
    return approval_service.process_cancel_quest(action.user_id, action.history_id)

@router.post("/reward/purchase", response_model=PurchaseResponse)
def purchase_reward(action: RewardAction):
    return shop_service.process_purchase_reward(action.user_id, action.reward_id)

@router.get("/family/chronicle")
def get_family_chronicle():
    return user_service.get_family_chronicle()

# /sync_master と実装は同一(どちらも GameSystem.sync_master_data)。#739 の認可も揃える。
@router.post("/seed", response_model=SyncResponse)
def seed_data_endpoint(action: SyncMasterAction):
    return game_system.sync_master_data_as_admin(action.admin_id)

@router.post("/user/update")
def update_user_avatar(action: UpdateUserAction):
    return user_service.update_avatar(action.user_id, action.avatar_url)

# Issue #547: reset_game.py が別プロセスから直接DBを書き換えていたユーザーリセットを
# サーバーAPI経由に置き換える。権限チェック(admin_idがrole_adultか)はProcessApproveQuest等
# と同様サービス層(UserService.reset_user_data)で行う。
@router.post("/admin/reset_user", response_model=ResetUserResponse)
def reset_user(action: ResetUserAction):
    return user_service.reset_user_data(action.admin_id, action.target_user_id)

# #442: AvatarUploader.tsxの2段階アップロード(画像アップロード→ユーザーへの紐付け)の
# うち2段階目が失敗した際、1段階目でアップロード済みの画像をロールバック削除するための
# エンドポイント。まだ紐付いていない自分自身のアップロード直後の画像のみが対象になる
# よう、削除前にどのユーザーにも参照されていないことをサービス層で確認する。
# ベストエフォートの後始末のため、削除できなくても(既に無い/他ユーザーが参照中等)
# エラーにはせず状態を返すのみとする。
@router.delete("/upload/{filename}")
def delete_uploaded_image(filename: str):
    deleted = user_service.delete_unlinked_avatar(filename)
    return {"status": "deleted" if deleted else "skipped"}

@router.post("/upload")
async def upload_image(file: UploadFile = File(...)):
    try:
        url = await user_service.save_avatar_image(file)
        return {"url": url}
    except InvalidImageError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ImageTooLargeError as e:
        raise HTTPException(status_code=413, detail=str(e))
    except Exception:
        logger.exception("Upload failed")
        raise HTTPException(status_code=500, detail="画像の保存に失敗しました")


@router.post("/test_sound")
def test_sound(req: SoundTestRequest):
    if req.sound_key not in config.SOUND_MAP:
        raise HTTPException(status_code=400, detail=f"Invalid sound key. Options: {list(config.SOUND_MAP.keys())}")

    sound_manager.play(req.sound_key)
    return {"status": "playing", "key": req.sound_key}

@router.get("/inventory/{user_id}")
def get_inventory(user_id: str):
    return inventory_service.get_user_inventory(user_id)

@router.get("/tv_block")
def get_tv_block():
    """休日のテレビおやすみ時間帯の状態(全員共通)。画面上部の常時表示用。平日・ロック無し環境はnull。"""
    return switchbot_service.get_tv_block_state()

@router.get("/gear/{user_id}", response_model=GearStateResponse)
def get_gear(user_id: str):
    """すごろくのあとの遊びとガチャの状態。読み取り専用。"""
    return get_gear_state(user_id)

@router.post("/gear/{user_id}/draw", response_model=GearDrawResponse)
def draw_gear(user_id: str):
    """ガチャを1回引く。引ける分が無ければ409。"""
    return draw_special_gear(user_id)

@router.post("/gear/{user_id}/medal", response_model=GearStateResponse)
def use_medal_for_gear(user_id: str):
    """ちいさなメダルを1枚使い、ガチャを1回引けるようにする。使えなければ409。"""
    return exchange_medal_for_draw(user_id)

@router.post("/inventory/use", response_model=UseItemResponse)
def use_item(action: UseItemAction):
    return inventory_service.use_item(action.user_id, action.inventory_id)