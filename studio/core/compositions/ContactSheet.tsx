import React from 'react';
import { AbsoluteFill, Freeze, type CalculateMetadataFunction } from 'remotion';
import { EpisodeContextProvider } from '../episode-context';
import { LayoutProvider } from '../layout-context';
import { getPack } from '../packs';
import { SceneLayers } from '../scene-track';
import type { EpisodeSpec } from '../schema/episode';
import { secToFrames, type Word } from '../timing';

export const CONTACT = { cols: 4, cellW: 480, cellH: 270, labelH: 36 } as const;

export type ContactSheetProps = { spec: EpisodeSpec; words: Word[] };

export const contactSheetHeight = (scenes: number) =>
  Math.ceil(scenes / CONTACT.cols) * (CONTACT.cellH + CONTACT.labelH);

const fmt = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;

export const ContactSheet: React.FC<ContactSheetProps> = ({ spec, words }) => {
  const pack = getPack(spec.style);
  const scale = CONTACT.cellW / 1920;
  return (
    <AbsoluteFill style={{ backgroundColor: '#222226' }}>
      {spec.scenes.map((scene, i) => {
        const from = secToFrames(scene.start, spec.fps);
        const mid = Math.floor((secToFrames(scene.end, spec.fps) - from) / 2);
        const x = (i % CONTACT.cols) * CONTACT.cellW;
        const y = Math.floor(i / CONTACT.cols) * (CONTACT.cellH + CONTACT.labelH);
        return (
          <div key={scene.id} style={{ position: 'absolute', left: x, top: y, width: CONTACT.cellW }}>
            <div style={{ position: 'relative', width: CONTACT.cellW, height: CONTACT.cellH, overflow: 'hidden' }}>
              <div style={{ position: 'absolute', width: 1920, height: 1080, transform: `scale(${scale})`, transformOrigin: 'top left' }}>
                <LayoutProvider width={1920} height={1080}>
                  <Freeze frame={mid}>
                    <EpisodeContextProvider value={{ words, sceneStartFrame: from }}>
                      <SceneLayers scene={scene} pack={pack} aspect="16:9" />
                    </EpisodeContextProvider>
                  </Freeze>
                </LayoutProvider>
              </div>
            </div>
            <div style={{ height: CONTACT.labelH, color: '#fff', fontFamily: 'Inter', fontSize: 18, lineHeight: `${CONTACT.labelH}px`, paddingLeft: 8 }}>
              {scene.id} · {fmt(scene.start)}–{fmt(scene.end)} · {scene.layers.map((l) => l.component).join(' + ')}
            </div>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

export const contactSheetMetadata: CalculateMetadataFunction<ContactSheetProps> = ({ props }) => ({
  // Freeze clamps to the composition range, so the duration must cover every scene midpoint (a Still has 1 frame).
  durationInFrames: Math.max(1, secToFrames(props.spec.duration, props.spec.fps)),
  fps: props.spec.fps,
  width: CONTACT.cols * CONTACT.cellW,
  height: contactSheetHeight(props.spec.scenes.length),
});
