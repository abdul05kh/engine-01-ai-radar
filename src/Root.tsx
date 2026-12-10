import React from "react";
import { Composition, staticFile } from "remotion";
import { TechRepoCard } from "./TechRepoCard";
import type { TimelineData } from "./types";

const FALLBACK_TIMELINE: TimelineData = {
  fps: 30,
  width: 1080,
  height: 1920,
  total_duration_ms: 30000,
  total_frames: 900,
  voice: "en-US-AndrewMultilingualNeural",
  audio_lufs: -14.0,
  audio_true_peak_db: -1.0,
  title: "3 Free AI GitHub Repos Replacing Paid Dev Tools",
  cover_headline: "3 FREE AI REPOS",
  pinned_comment: "Comment REPO for direct links!",
  audio_path: "work/master_audio.wav",
  scenes: [],
  caption_cards: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="TechRepoCard"
      component={TechRepoCard}
      durationInFrames={900}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{ timeline: FALLBACK_TIMELINE }}
      calculateMetadata={async () => {
        try {
          const res = await fetch(staticFile("timeline.json"));
          if (res.ok) {
            const timeline = (await res.json()) as TimelineData;
            return {
              durationInFrames: Math.max(30, timeline.total_frames),
              fps: timeline.fps || 30,
              width: timeline.width || 1080,
              height: timeline.height || 1920,
              props: { timeline },
            };
          }
        } catch {
          // Use fallback metadata if timeline.json not yet generated
        }
        return {
          durationInFrames: 900,
          fps: 30,
          width: 1080,
          height: 1920,
          props: { timeline: FALLBACK_TIMELINE },
        };
      }}
    />
  );
};
