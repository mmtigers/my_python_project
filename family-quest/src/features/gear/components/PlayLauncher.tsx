import React from 'react';
import { User } from '@/types';
import { isPictureUser } from '@/lib/pictureUi';
import { isParentUser } from '@/lib/userRole';
import GearLauncher from './GearLauncher';
import PlushLauncher from './PlushLauncher';
import SouvenirLauncher from './SouvenirLauncher';

interface PlayLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    compact?: boolean;
}

/** すごろくのあとの遊び・ガチャの入口を、人ごとに出し分ける(開くアプリは lib/playApp.ts)。 */
const PlayLauncher: React.FC<PlayLauncherProps> = ({ user, onOpen, compact }) => {
    if (isParentUser(user)) return <SouvenirLauncher user={user} onOpen={onOpen} compact={compact} />;
    if (isPictureUser(user)) return <PlushLauncher user={user} onOpen={onOpen} compact={compact} />;
    return <GearLauncher user={user} onOpen={onOpen} compact={compact} />;
};

export default PlayLauncher;
