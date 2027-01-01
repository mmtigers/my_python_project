// family-quest/src/lib/apiClient.ts

import { InventoryResponse, TvBlockState } from "../types";
import { GearState, gearDrawSchema, gearStateSchema, inventoryResponseSchema, tvBlockStateSchema } from './gameDataSchema';

// 現在の環境に最も適したBASE_URLを動的に判定する
const getBaseUrl = (): string => {
    // 1. .envで明示的に指定されている場合 (ローカル開発環境など)
    if (import.meta.env.VITE_API_URL) {
        return import.meta.env.VITE_API_URL;
    }
    // 2. 指定がない場合は、ブラウザが現在アクセスしているドメインをそのまま使用する
    return typeof window !== 'undefined' ? window.location.origin : '';
};

const BASE_URL: string = getBaseUrl();

interface RequestOptions extends RequestInit {
    headers?: Record<string, string>;
}

// 汎用的なAPIレスポンス型
export interface ApiResponse<T = unknown> {
    status?: string;
    data?: T;
    [key: string]: unknown;
}

interface ErrorResponse {
    detail?: string | unknown;
}

// #412(F-L3): FastAPIのバリデーションエラー(422)は detail が
// [{loc, msg, type}, ...] という配列で返る。以前は文字列以外の detail を
// 一律 `API Error: ${status}` にフォールバックしていたため、422の具体的な
// エラー内容(どのフィールドが不正か等)がユーザーにもconsoleにも伝わらなかった。
function extractDetailMessage(detail: unknown): string | undefined {
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
        const messages = detail
            .map(item => (item && typeof item === 'object' && 'msg' in item)
                ? String((item as { msg: unknown }).msg)
                : null)
            .filter((m): m is string => !!m);
        if (messages.length > 0) return messages.join(' / ');
    }
    return undefined;
}

export class ApiClient {
    private baseUrl: string;

    constructor(baseUrl: string) {
        // #476: VITE_API_URL等に末尾スラッシュ付きの値が設定されていても、
        // cleanEndpoint(先頭に'/'を付与)と結合した際に「//」が生じないよう、
        // 末尾のスラッシュをここで正規化しておく。
        this.baseUrl = baseUrl.replace(/\/+$/, '');
    }

    /** エンドポイントを絶対URLにする(sendBeacon のように ApiClient 経由で送れない呼び出し用)。 */
    url(endpoint: string): string {
        const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
        return `${this.baseUrl}${cleanEndpoint}`;
    }

    async get<T>(endpoint: string): Promise<T> {
        return this._request<T>(endpoint, { method: 'GET' });
    }

    async post<T>(endpoint: string, body: Record<string, unknown>): Promise<T> {
        return this._request<T>(endpoint, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(body),
        });
    }

    // multipart/form-data 用のPOST。Content-Typeを明示的に指定しないことで、
    // ブラウザにboundary付きのヘッダーを自動生成させる（手動指定するとboundaryが
    // 欠落しリクエストが壊れるため）。
    async postForm<T>(endpoint: string, formData: FormData): Promise<T> {
        return this._request<T>(endpoint, {
            method: 'POST',
            body: formData,
        });
    }

    async put<T>(endpoint: string, body: Record<string, unknown>): Promise<T> {
        return this._request<T>(endpoint, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(body),
        });
    }

    async delete<T>(endpoint: string): Promise<T> {
        return this._request<T>(endpoint, { method: 'DELETE' });
    }

    private async _request<T>(endpoint: string, options: RequestOptions): Promise<T> {
        const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
        const url = `${this.baseUrl}${cleanEndpoint}`;

        try {
            const response = await fetch(url, options);
            if (!response.ok) {
                const errorData = await response.json().catch(() => ({})) as ErrorResponse;
                const errorMessage = extractDetailMessage(errorData.detail) ?? `API Error: ${response.status}`;
                throw new Error(errorMessage);
            }
            // #412(F-L3): 204 No Content や空ボディの成功レスポンス(cancel/reject等の
            // 一部エンドポイント)に対して response.json() を呼ぶと
            // "Unexpected end of JSON input" で失敗していた。ボディを一度テキストとして
            // 読み、空ならパースせずに undefined を返す。
            if (response.status === 204) return undefined as T;
            const text = await response.text();
            return (text ? JSON.parse(text) : undefined) as T;
        } catch (error) {
            console.error(`API Request Failed [${endpoint}]:`, error);
            // #412(F-L3): 上のthrow new Error(errorMessage)(HTTPエラー応答)はそのまま
            // 透過させる。それ以外(fetch自体の失敗によるTypeError、あるいは不正な
            // JSONによるSyntaxError)は、"Failed to fetch"のような生のブラウザ文言が
            // そのままモーダルに表示されてしまうのを避け、意味の伝わる文言に変換する。
            if (error instanceof TypeError || error instanceof SyntaxError) {
                // 元の例外は cause に残す(画面の文言は差し替えても、原因の追跡はできるように)。
                throw new Error('通信エラーが発生しました。ネットワーク接続をご確認のうえ、再度お試しください。', { cause: error });
            }
            throw error;
        }
    }

    // --- Inventory Methods ---
    async fetchInventory(userId: string): Promise<InventoryResponse> {
        // #659: 取得境界で形状を検証する(gameData / purchase と同じ方針)。
        const raw = await this.get<unknown>(`/api/quest/inventory/${userId}`);
        return inventoryResponseSchema.parse(raw) as InventoryResponse;
    }

    // 休日のテレビおやすみ時間帯(全員共通)。平日・ロック無し環境はnull。
    async fetchTvBlock(): Promise<TvBlockState | null> {
        const raw = await this.get<unknown>('/api/quest/tv_block');
        return tvBlockStateSchema.nullable().parse(raw) as TvBlockState | null;
    }

    // 「はぐるまで あそぶ」を今遊べるかと、今日の持ち時間・とくべつガチャの状態。
    async fetchGearState(userId: string): Promise<GearState> {
        const raw = await this.get<unknown>(`/api/quest/gear/${encodeURIComponent(userId)}`);
        return gearStateSchema.parse(raw);
    }

    // とくべつガチャを1回引く。何が出るかはサーバーが決める。
    async drawSpecialGear(userId: string): Promise<string> {
        const raw = await this.post<unknown>(`/api/quest/gear/${encodeURIComponent(userId)}/draw`, {});
        return gearDrawSchema.parse(raw).kind;
    }

    // ちいさなメダルを1枚使い、ガチャを1回引けるようにする。使った後の状態が返る。
    async useMedalForGear(userId: string): Promise<GearState> {
        const raw = await this.post<unknown>(`/api/quest/gear/${encodeURIComponent(userId)}/medal`, {});
        return gearStateSchema.parse(raw);
    }

    async useItem(userId: string, inventoryId: number): Promise<ApiResponse> {
        return this.post<ApiResponse>('/api/quest/inventory/use', { user_id: userId, inventory_id: inventoryId });
    }
}

export const apiClient = new ApiClient(BASE_URL);