import { createContext, useContext } from 'react';
import type { Word } from './timing';

export type EpisodeContextValue = {
  words: Word[];
  /** Absolute frame where the current scene starts; Captions adds it to the local frame. */
  sceneStartFrame: number;
};

const Ctx = createContext<EpisodeContextValue>({ words: [], sceneStartFrame: 0 });

export const EpisodeContextProvider = Ctx.Provider;
export const useEpisodeContext = () => useContext(Ctx);
