import React from 'react';
import { User } from '@/types';
import { isPictureUser } from '@/lib/pictureUi';
import { isParentUser } from '@/lib/userRole';
import { isHomeworkPending, RoutineFlowState } from '@/lib/routineDataSchema';
import GearLauncher from './GearLauncher';
import PlushLauncher from './PlushLauncher';
import SouvenirLauncher from './SouvenirLauncher';

interface PlayLauncherProps {
    user: User;
    onOpen: (user: User) => void;
    pmFlow: RoutineFlowState | undefined;
    compact?: boolean;
}

/** すごろくのあとの遊び・ガチャの入口を、人ごとに出し分ける(開くアプリは lib/playApp.ts)。 */
const PlayLauncher: React.FC<PlayLauncherProps> = ({ user, onOpen, pmFlow, compact }) => {
    if (isParentUser(user)) return <SouvenirLauncher user={user} onOpen={onOpen} compact={compact} />;
    if (isPictureUser(user)) return <PlushLauncher user={user} onOpen={onOpen} pmFlow={pmFlow} compact={compact} />;
    return <GearLauncher user={user} onOpen={onOpen} homeworkPending={isHomeworkPending(pmFlow)} compact={compact} />;
};

export default PlayLauncher;
