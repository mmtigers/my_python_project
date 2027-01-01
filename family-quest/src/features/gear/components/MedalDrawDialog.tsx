import React from 'react';
import { User } from '@/types';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { useMedalForGear } from '@/hooks/useGearState';

interface MedalDrawDialogProps {
    user: User;
    onClose: () => void;
    // メダルを使えたとき(ガチャが1回引けるようになっている)。
    onExchanged: (user: User) => void;
}

/** ちいさなメダルを1枚使って、ガチャを1回引くかの確認(要件確認済み、2027-01-02)。 */
const MedalDrawDialog: React.FC<MedalDrawDialogProps> = ({ user, onClose, onExchanged }) => {
    const { mutate, isPending, isSuccess, error } = useMedalForGear(user.user_id);

    return (
        <Modal isOpen onClose={onClose} title="メダルで ガチャ" preventClose={isPending}>
            <div className="p-4 text-center">
                {/* 文字を読まなくても「メダルがガチャになる」と分かるようにする。 */}
                <p aria-hidden="true" className="text-5xl mb-3">🏅➡️🎁</p>
                <p className="mb-4 break-keep">ちいさなメダルを 1まい つかって、ガチャを 1かい ひきますか？</p>
                {error && <p role="alert" className="mb-4 font-bold">{error.message}</p>}
                <div className="flex gap-4 justify-center">
                    <Button variant="secondary" onClick={onClose} disabled={isPending}>キャンセル</Button>
                    <Button
                        variant="primary"
                        onClick={() => mutate(undefined, { onSuccess: () => onExchanged(user) })}
                        disabled={isSuccess}
                        isLoading={isPending}
                    >
                        はい
                    </Button>
                </div>
            </div>
        </Modal>
    );
};

export default MedalDrawDialog;
