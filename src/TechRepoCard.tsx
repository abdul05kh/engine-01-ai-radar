import React from "react";
import {
  AbsoluteFill,
  Audio,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type {
  BenchmarkRacePayload,
  CameraMove,
  DmMockupCtaPayload,
  EntryPhysics,
  IsometricDemoPayload,
  KineticHookPayload,
  NodeCollapsePayload,
  SceneItem,
  ShotDirection,
  SurfaceMood,
  TimelineData,
  TransitionIn,
  VisualArchetype,
} from "./types";

const SAFE_MARGIN = 90;
const TOP_HUD_TOP = 90;
const TOP_HUD_HEIGHT = 120; // 90..210px
const LOOP_RAIL_TOP = 222;
const LOOP_RAIL_HEIGHT = 56; // 222..278px
const STAGE_TOP = 295;
const STAGE_HEIGHT = 1105; // 295..1400px
const CAPTION_ZONE_TOP = 1440;
const CAPTION_ZONE_HEIGHT = 280; // 1440..1720px (strictly isolated)
const CTA_ZONE_TOP = 1735;
const CTA_ZONE_HEIGHT = 110; // 1735..1845px (hidden on Scenes 1-4, slammed in on Scene 5)
const CRIMSON = "#E11D48";
const LOOP_TRACK_BG = "#F4F4F2";
const DEFAULT_LOOP_NODES = ["HOOK", "REPO 01", "REPO 02", "REPO 03", "UNLOCK"];

const DEFAULT_SHOT_DIRECTION: ShotDirection = {
  camera_move: "snap_push",
  entry_physics: "anticipation_overshoot",
  surface_mood: "apple_light",
  focal_target: "header",
  transition_in: "flash_cut",
};

const ARCHETYPES: VisualArchetype[] = [
  "kinetic_hook",
  "isometric_demo",
  "benchmark_race",
  "node_collapse",
  "dm_mockup_cta",
];

const formatStars = (n: number): string => {
  return Math.max(0, Math.round(n)).toLocaleString("en-US");
};

const formatMetricNumber = (val: number, referenceEnd: number): string => {
  const needsDecimal = Math.abs(referenceEnd % 1) > 0.01 || Math.abs(val) < 10;
  if (needsDecimal && Math.abs(val) < 100) {
    return val.toFixed(1);
  }
  return Math.round(val).toLocaleString("en-US");
};

export interface DirectedMotionState {
  translateX: number;
  translateY: number;
  scale: number;
  scaleX: number;
  scaleY: number;
  blurPx: number;
  opacity: number;
}

export function useDirectedMotion(
  frame: number,
  startFrame: number,
  physics: EntryPhysics,
  impactFrame?: number
): DirectedMotionState {
  const t = Math.max(0, frame - startFrame);

  if (physics === "anticipation_overshoot") {
    if (t <= 2) {
      const wind = interpolate(t, [0, 2], [0, 1], { extrapolateRight: "clamp" });
      return {
        translateX: 0,
        translateY: -10 * wind,
        scale: interpolate(wind, [0, 1], [0.95, 0.92]),
        scaleX: 1,
        scaleY: 1,
        blurPx: 0,
        opacity: 1,
      };
    }
    if (t <= 7) {
      const snap = interpolate(t, [2, 7], [0, 1], { extrapolateRight: "clamp" });
      return {
        translateX: 0,
        translateY: interpolate(snap, [0, 1], [-10, 6]),
        scale: interpolate(snap, [0, 1], [0.92, 1.03]),
        scaleX: 1,
        scaleY: interpolate(snap, [0, 0.5, 1], [1.05, 1.06, 1.0]),
        blurPx: interpolate(snap, [0, 0.5, 1], [1.5, 3, 1]),
        opacity: 1,
      };
    }
    if (t <= 12) {
      const settle = interpolate(t, [7, 12], [0, 1], { extrapolateRight: "clamp" });
      return {
        translateX: 0,
        translateY: interpolate(settle, [0, 1], [6, 0]),
        scale: interpolate(settle, [0, 1], [1.03, 1.0]),
        scaleX: 1,
        scaleY: 1,
        blurPx: interpolate(settle, [0, 1], [1, 0]),
        opacity: 1,
      };
    }
    return {
      translateX: 0,
      translateY: 0,
      scale: 1,
      scaleX: 1,
      scaleY: 1,
      blurPx: 0,
      opacity: 1,
    };
  }

  if (physics === "whip_smear") {
    if (t <= 5) {
      const p = interpolate(t, [0, 5], [0, 1], { extrapolateRight: "clamp" });
      return {
        translateX: interpolate(p, [0, 1], [140, 0]),
        translateY: 0,
        scale: 1,
        scaleX: interpolate(p, [0, 1], [1.22, 1.0]),
        scaleY: interpolate(p, [0, 1], [0.94, 1.0]),
        blurPx: interpolate(p, [0, 1], [4.5, 0]),
        opacity: interpolate(p, [0, 1], [0.75, 1]),
      };
    }
    return {
      translateX: 0,
      translateY: 0,
      scale: 1,
      scaleX: 1,
      scaleY: 1,
      blurPx: 0,
      opacity: 1,
    };
  }

  const impactOffset =
    impactFrame !== undefined
      ? Math.max(1, Math.min(6, impactFrame - startFrame))
      : 3;

  if (t < impactOffset) {
    const drop = interpolate(t, [0, impactOffset], [0, 1], {
      extrapolateRight: "clamp",
    });
    return {
      translateX: 0,
      translateY: interpolate(drop, [0, 1], [-64, 0]),
      scale: interpolate(drop, [0, 1], [1.14, 1.0]),
      scaleX: 1,
      scaleY: 1,
      blurPx: interpolate(drop, [0, 1], [2.5, 0]),
      opacity: interpolate(drop, [0, 1], [0.85, 1]),
    };
  }

  const shakeT = t - impactOffset;
  if (shakeT === 0) {
    return { translateX: 4, translateY: 4, scale: 0.985, scaleX: 1, scaleY: 1, blurPx: 0, opacity: 1 };
  }
  if (shakeT === 1) {
    return { translateX: -4, translateY: -3, scale: 1.015, scaleX: 1, scaleY: 1, blurPx: 0, opacity: 1 };
  }
  if (shakeT === 2) {
    return { translateX: 2, translateY: -2, scale: 1.005, scaleX: 1, scaleY: 1, blurPx: 0, opacity: 1 };
  }

  return {
    translateX: 0,
    translateY: 0,
    scale: 1,
    scaleX: 1,
    scaleY: 1,
    blurPx: 0,
    opacity: 1,
  };
}

function getCameraTransform(
  cameraMove: CameraMove,
  localFrame: number,
  sceneDurationFrames: number
): { x: number; y: number; scale: number; rotateYDeg: number; rotateXDeg: number; rotateZDeg: number } {
  const dur = Math.max(15, sceneDurationFrames);
  const progress = Math.min(1, Math.max(0, localFrame / dur));
  const entryEase = interpolate(localFrame, [0, 10], [1, 0], { extrapolateRight: "clamp" });

  switch (cameraMove) {
    case "snap_push": {
      const pushSweep = interpolate(progress, [0, 1], [0.92, 1.0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      return {
        x: 0,
        y: interpolate(progress, [0, 1], [6, -4]),
        scale: pushSweep,
        rotateYDeg: 0,
        rotateXDeg: 2.2 * entryEase,
        rotateZDeg: 0,
      };
    }
    case "whip_left": {
      return {
        x: 90 * entryEase + interpolate(progress, [0, 1], [0, -6]),
        y: 0,
        scale: interpolate(progress, [0, 1], [0.94, 1.0]),
        rotateYDeg: -14 * entryEase,
        rotateXDeg: 0,
        rotateZDeg: -0.7 * entryEase,
      };
    }
    case "whip_right": {
      return {
        x: -90 * entryEase + interpolate(progress, [0, 1], [0, 6]),
        y: 0,
        scale: interpolate(progress, [0, 1], [0.94, 1.0]),
        rotateYDeg: 14 * entryEase,
        rotateXDeg: 0,
        rotateZDeg: 0.7 * entryEase,
      };
    }
    case "dolly_pull": {
      // Keep outer stage <= 1.0 so SceneHeaderStrip never clips; inner arena runs macro pull-back
      const wideDrift = interpolate(progress, [0, 1], [1.0, 0.96], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      return {
        x: 0,
        y: interpolate(progress, [0, 1], [-4, 4]),
        scale: wideDrift,
        rotateYDeg: 0,
        rotateXDeg: -2.0 * entryEase,
        rotateZDeg: 0,
      };
    }
    case "impact_shake": {
      const decay = localFrame < 7 ? Math.pow(0.62, localFrame) : 0;
      const sx = localFrame % 2 === 0 ? 6 * decay : -6 * decay;
      const sy = localFrame % 3 === 0 ? 5 * decay : -5 * decay;
      const slamScale = interpolate(localFrame, [0, 6], [0.94, 1.0], {
        extrapolateRight: "clamp",
      });
      return {
        x: sx,
        y: sy,
        scale: localFrame < 6 ? slamScale : interpolate(progress, [0.1, 1], [0.985, 1.0]),
        rotateYDeg: 0,
        rotateXDeg: 0,
        rotateZDeg: localFrame < 4 ? (localFrame % 2 === 0 ? 0.5 : -0.5) * decay : 0,
      };
    }
  }
}

function getTransitionOverlay(
  transitionIn: TransitionIn,
  localFrame: number,
  isFirstScene: boolean
): { scaleX: number; scale: number; rotateYDeg: number; blurPx: number; flashOpacity: number } {
  if (isFirstScene || localFrame >= 7) {
    return { scaleX: 1, scale: 1, rotateYDeg: 0, blurPx: 0, flashOpacity: 0 };
  }
  if (transitionIn === "whip_cut") {
    const p = interpolate(localFrame, [0, 6], [1, 0], { extrapolateRight: "clamp" });
    return {
      scaleX: 1 + 0.08 * p,
      scale: 1,
      rotateYDeg: 10 * p,
      blurPx: 3.5 * p,
      flashOpacity: 0.16 * p,
    };
  }
  if (transitionIn === "zoom_through") {
    const p = interpolate(localFrame, [0, 7], [1, 0], { extrapolateRight: "clamp" });
    return {
      scaleX: 1,
      scale: 1 + 0.16 * p,
      rotateYDeg: -6 * p,
      blurPx: 2.5 * p,
      flashOpacity: 0.12 * p,
    };
  }
  const p = interpolate(localFrame, [0, 5], [1, 0], { extrapolateRight: "clamp" });
  return {
    scaleX: 1,
    scale: 1 + 0.04 * p,
    rotateYDeg: 0,
    blurPx: 0,
    flashOpacity: 0.48 * p,
  };
}

interface MoodTheme {
  bg: string;
  gridDot: string;
  cardBg: string;
  cardBorder: string;
  textPrimary: string;
  textSecondary: string;
  hudBg: string;
  hudBorder: string;
  pillBg: string;
  pillText: string;
  footerBg: string;
  footerBorder: string;
  isDark: boolean;
}

function getMoodTheme(mood: SurfaceMood, accent: string): MoodTheme {
  if (mood === "spotlight_invert") {
    return {
      bg: "#060913",
      gridDot: "#1E293B",
      cardBg: "#0F172A",
      cardBorder: `${accent}AA`,
      textPrimary: "#F8FAFC",
      textSecondary: "#94A3B8",
      hudBg: "rgba(15, 23, 42, 0.92)",
      hudBorder: "#334155",
      pillBg: "#1E293B",
      pillText: "#E2E8F0",
      footerBg: "#090E1A",
      footerBorder: "#1E293B",
      isDark: true,
    };
  }
  if (mood === "terminal_dark") {
    return {
      bg: "#090D16",
      gridDot: "#1E293B",
      cardBg: "#111827",
      cardBorder: `${accent}88`,
      textPrimary: "#F1F5F9",
      textSecondary: "#9CA3AF",
      hudBg: "rgba(17, 24, 39, 0.94)",
      hudBorder: "#374151",
      pillBg: "#1F2937",
      pillText: "#D1D5DB",
      footerBg: "#0B0F19",
      footerBorder: "#1F2937",
      isDark: true,
    };
  }
  return {
    bg: "#F5F7FA",
    gridDot: "#CBD5E1",
    cardBg: "#FFFFFF",
    cardBorder: `${accent}44`,
    textPrimary: "#0F172A",
    textSecondary: "#475569",
    hudBg: "rgba(255, 255, 255, 0.94)",
    hudBorder: "#CBD5E1",
    pillBg: "#F1F5F9",
    pillText: "#475569",
    footerBg: "#F8FAFC",
    footerBorder: "#E2E8F0",
    isDark: false,
  };
}

interface SceneProps {
  scene: SceneItem;
  allScenes: SceneItem[];
  theme: MoodTheme;
  localFrame: number;
  localSec: number;
  sceneSpanFrames: number;
  sceneProgress: number;
  fps: number;
}

const SceneHeaderStrip: React.FC<{
  slotNum: number;
  repoName: string;
  tagline: string;
  badgeText: string;
  accent: string;
  theme: MoodTheme;
}> = ({ slotNum, repoName, tagline, badgeText, accent, theme }) => (
  <div
    style={{
      backgroundColor: theme.cardBg,
      border: `2px solid ${theme.cardBorder}`,
      borderRadius: 24,
      padding: "20px 26px",
      display: "flex",
      flexDirection: "column",
      gap: 8,
      boxShadow: theme.isDark
        ? `0 18px 40px rgba(0, 0, 0, 0.45), 0 0 0 4px ${accent}22`
        : `0 14px 36px rgba(15, 23, 42, 0.08), 0 0 0 4px ${accent}14`,
    }}
  >
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
      <span
        style={{
          fontFamily: '"JetBrains Mono", "Consolas", monospace',
          fontSize: 17,
          fontWeight: 900,
          letterSpacing: 1,
          color: theme.isDark ? "#FFFFFF" : accent,
          backgroundColor: `${accent}24`,
          border: `1.5px solid ${accent}77`,
          padding: "5px 14px",
          borderRadius: 999,
        }}
      >
        REPO #0{slotNum}
      </span>
      <span
        style={{
          fontFamily: '"JetBrains Mono", "Consolas", monospace',
          fontSize: 17,
          fontWeight: 800,
          color: theme.pillText,
          backgroundColor: theme.pillBg,
          padding: "5px 14px",
          borderRadius: 10,
        }}
      >
        {badgeText}
      </span>
    </div>
    <div
      style={{
        fontFamily: '"JetBrains Mono", "Consolas", monospace',
        fontSize: repoName.length > 30 ? 30 : repoName.length > 22 ? 36 : 42,
        fontWeight: 900,
        color: theme.textPrimary,
        whiteSpace: "nowrap",
        overflow: "hidden",
        textOverflow: "ellipsis",
      }}
    >
      {repoName}
    </div>
    <div
      style={{
        fontSize: tagline.length > 48 ? 22 : 25,
        fontWeight: 600,
        color: theme.textSecondary,
        whiteSpace: "nowrap",
        overflow: "hidden",
        textOverflow: "ellipsis",
      }}
    >
      {tagline}
    </div>
  </div>
);

/* ============================================================================
 * ARCHETYPE 1: kinetic_hook (Scene 1)
 * Giant 130px kinetic typography slamming center-screen + 3 floating SaaS
 * pills that physically crack/shatter and fall away. Zero terminal/flow boxes.
 * ==========================================================================*/
const KineticHookScene: React.FC<SceneProps> = ({
  scene,
  allScenes,
  theme,
  localFrame,
  localSec,
  fps,
}) => {
  const rawPayload = scene.visual_payload as KineticHookPayload | undefined;
  const payload: KineticHookPayload =
    rawPayload && rawPayload.kind === "kinetic_hook"
      ? rawPayload
      : {
          kind: "kinetic_hook",
          kinetic_words: scene.tagline.toUpperCase().split(/\s+/).slice(0, 3),
          shatter_pills: allScenes.slice(1, 4).map((s) => s.repo_name.split("/").pop() || s.repo_name),
          sub_badge: `${formatStars(scene.stars)}+ STARS`,
        };

  const words = payload.kinetic_words.slice(0, 4);
  const pills = payload.shatter_pills.slice(0, 3);
  const pillPositions = [
    { top: 24, left: 16, tilt: -5 },
    { top: 68, right: 16, tilt: 6 },
    { top: 706, left: 255, tilt: -3 },
  ];

  const rehookAppear = spring({
    frame: Math.max(0, localFrame - Math.round(1.32 * fps)),
    fps,
    config: { damping: 14, stiffness: 200, mass: 0.7 },
  });

  return (
    <div
      style={{
        position: "relative",
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
      }}
    >
      {/* Giant Full-Bleed Kinetic Words Slamming Center-Screen */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 14,
          marginTop: -128,
          width: "100%",
        }}
      >
        {words.map((word, idx) => {
          const slamStart = idx * 8;
          const slam = spring({
            frame: Math.max(0, localFrame - slamStart),
            fps,
            config: { damping: 12, stiffness: 260, mass: 0.65 },
          });
          const visible = localFrame >= slamStart;
          const wordFontSize = word.length > 9 ? 94 : word.length > 7 ? 112 : 130;
          const isAccentWord = idx === words.length - 1;
          return (
            <div
              key={`kword-${idx}`}
              style={{
                fontSize: wordFontSize,
                fontWeight: 950,
                lineHeight: 0.96,
                letterSpacing: -4,
                textTransform: "uppercase",
                textAlign: "center",
                color: isAccentWord ? "#FFFFFF" : theme.textPrimary,
                backgroundColor: isAccentWord ? scene.accent_color : "transparent",
                padding: isAccentWord ? "10px 34px" : "0 12px",
                borderRadius: isAccentWord ? 26 : 0,
                boxShadow: isAccentWord
                  ? `0 22px 50px ${scene.accent_color}55`
                  : undefined,
                opacity: visible ? interpolate(slam, [0, 1], [0, 1]) : 0,
                transform: `scale(${visible ? interpolate(slam, [0, 1], [1.55, 1.0]) : 1.55}) translateY(${visible ? interpolate(slam, [0, 1], [28, 0]) : 28}px)`,
                maxWidth: "100%",
                whiteSpace: "nowrap",
              }}
            >
              {word}
            </div>
          );
        })}
      </div>

      {/* 3 Floating SaaS Subscription Pills that Crack/Shatter & Fall Away */}
      {pills.map((label, pIdx) => {
        const pos = pillPositions[pIdx] ?? pillPositions[0];
        const crackStart = 0.72 + pIdx * 0.22;
        const crackProgress = interpolate(
          localSec,
          [crackStart, crackStart + 0.14],
          [0, 1],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        );
        const fallProgress = interpolate(
          localSec,
          [crackStart + 0.12, crackStart + 0.72],
          [0, 1],
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
        );
        const entryPop = spring({
          frame: Math.max(0, localFrame - pIdx * 3),
          fps,
          config: { damping: 14, stiffness: 220, mass: 0.6 },
        });
        const pillOpacity = (1 - fallProgress) * interpolate(entryPop, [0, 1], [0, 1]);
        if (pillOpacity <= 0.01) {
          return null;
        }

        const fallY = fallProgress * fallProgress * 460;
        const splitGap = fallProgress * 46;
        const leftRot = pos.tilt - fallProgress * 26;
        const rightRot = pos.tilt + fallProgress * 28;
        const spaceSplitIdx = label.indexOf(" ");
        const splitAt = spaceSplitIdx > 0 ? spaceSplitIdx : Math.ceil(label.length / 2);
        const leftPart = label.slice(0, splitAt).trim();
        const rightPart = label.slice(splitAt).trim();

        return (
          <div
            key={`pill-${pIdx}`}
            style={{
              position: "absolute",
              top: pos.top,
              left: "left" in pos ? pos.left : undefined,
              right: "right" in pos ? pos.right : undefined,
              opacity: pillOpacity,
              pointerEvents: "none",
            }}
          >
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              {/* Left cracked shard */}
              <div
                style={{
                  backgroundColor: "#FEF2F2",
                  border: "2.5px solid #EF4444",
                  borderRight: crackProgress > 0.1 ? "2px dashed #EF4444" : "none",
                  borderRadius: "999px 6px 6px 999px",
                  padding: "13px 10px 13px 22px",
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 22,
                  fontWeight: 900,
                  color: "#B91C1C",
                  boxShadow: "0 14px 32px rgba(239, 68, 68, 0.22)",
                  transform: `translate(${-splitGap}px, ${fallY}px) rotate(${leftRot}deg) scale(${interpolate(entryPop, [0, 1], [0.75, 1])})`,
                  textDecoration: crackProgress > 0.2 ? "line-through" : "none",
                  whiteSpace: "nowrap",
                }}
              >
                {leftPart}
              </div>
              {/* Right cracked shard */}
              <div
                style={{
                  backgroundColor: "#FEF2F2",
                  border: "2.5px solid #EF4444",
                  borderLeft: crackProgress > 0.1 ? "2px dashed #EF4444" : "none",
                  borderRadius: "6px 999px 999px 6px",
                  padding: "13px 22px 13px 10px",
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 22,
                  fontWeight: 900,
                  color: "#B91C1C",
                  boxShadow: "0 14px 32px rgba(239, 68, 68, 0.22)",
                  transform: `translate(${splitGap}px, ${fallY * 1.12}px) rotate(${rightRot}deg) scale(${interpolate(entryPop, [0, 1], [0.75, 1])})`,
                  textDecoration: crackProgress > 0.2 ? "line-through" : "none",
                  whiteSpace: "nowrap",
                }}
              >
                {rightPart}
              </div>

              {/* Fracture lightning SVG */}
              {crackProgress > 0.05 && fallProgress < 0.7 && (
                <svg
                  width="54"
                  height="64"
                  viewBox="0 0 54 64"
                  style={{
                    position: "absolute",
                    left: "50%",
                    top: -6,
                    transform: "translateX(-50%)",
                    opacity: crackProgress * (1 - fallProgress),
                  }}
                >
                  <polyline
                    points="28,2 18,22 33,34 20,60"
                    fill="none"
                    stroke="#DC2626"
                    strokeWidth="4.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              )}
            </div>
          </div>
        );
      })}

      {/* Re-Hook Bottom Preview Strip (rises cleanly on 0:02 re-hook beat) */}
      <div
        style={{
          position: "absolute",
          bottom: 24,
          left: 0,
          right: 0,
          display: "flex",
          flexDirection: "column",
          gap: 16,
          opacity: interpolate(rehookAppear, [0, 1], [0, 1]),
          transform: `translateY(${interpolate(rehookAppear, [0, 1], [32, 0])}px)`,
        }}
      >
        <div style={{ display: "flex", justifyContent: "center" }}>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 20,
              fontWeight: 900,
              letterSpacing: 1.2,
              color: scene.accent_color,
              backgroundColor: `${scene.accent_color}18`,
              border: `2px solid ${scene.accent_color}55`,
              padding: "10px 24px",
              borderRadius: 999,
            }}
          >
            {payload.sub_badge}
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 14 }}>
          {[1, 2, 3].map((slotIdx) => {
            const sc = allScenes[slotIdx];
            if (!sc) return null;
            return (
              <div
                key={`hook-preview-${slotIdx}`}
                style={{
                  backgroundColor: theme.cardBg,
                  border: `2px solid ${sc.accent_color}55`,
                  borderRadius: 20,
                  padding: "16px 18px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  boxShadow: "0 12px 26px rgba(15, 23, 42, 0.08)",
                }}
              >
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 14,
                    fontWeight: 900,
                    color: sc.accent_color,
                  }}
                >
                  PICK #0{slotIdx}
                </span>
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 20,
                    fontWeight: 800,
                    color: theme.textPrimary,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {sc.repo_name.split("/").pop()}
                </span>
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 15,
                    fontWeight: 700,
                    color: theme.textSecondary,
                  }}
                >
                  ★ {formatStars(sc.stars)}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * ARCHETYPE 2: isometric_demo (Scene 2 — Repo #1)
 * True 3D CSS isometric stage (perspective(1200px) rotateX(18deg) rotateY(-14deg))
 * with glowing wireframe mesh + live prompt cursor + macro zoom-in.
 * ==========================================================================*/
const IsometricDemoScene: React.FC<SceneProps> = ({
  scene,
  theme,
  localFrame,
  localSec,
  sceneSpanFrames,
  sceneProgress,
  fps,
}) => {
  const rawPayload = scene.visual_payload as IsometricDemoPayload | undefined;
  const payload: IsometricDemoPayload =
    rawPayload && rawPayload.kind === "isometric_demo"
      ? rawPayload
      : {
          kind: "isometric_demo",
          stage_label: scene.repo_name.split("/").pop()?.toUpperCase() || "LIVE STAGE",
          prompt_text: scene.terminal_cmd || scene.repo_name,
          ui_nodes: scene.flow_nodes,
          status_metric: `${formatStars(scene.stars)} ★`,
        };

  // Macro camera zoom-in inside the 3D isometric stage
  const isoZoom = interpolate(localSec, [0, 1.4, 3.8], [0.88, 1.04, 1.0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const floatY = Math.sin(localSec * 2.1) * 7;
  const meshPulse = 0.5 + 0.5 * Math.sin(localSec * 4.2);

  // Secondary 55% mid-scene beat: illuminate stage nodes + LIVE pulse
  const midBeatFrame = Math.round(sceneSpanFrames * 0.55);
  const isMidBeat = sceneProgress >= 0.55;
  const midBeatSpring = spring({
    frame: Math.max(0, localFrame - midBeatFrame),
    fps,
    config: { damping: 12, stiffness: 220, mass: 0.65 },
  });
  const livePulse = isMidBeat ? 0.5 + 0.5 * Math.sin(localSec * 9.0) : 0;

  // Live prompt typing + cursor click activation
  const promptStr = payload.prompt_text;
  const typeProgress = interpolate(localSec, [0.25, 1.85], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const typedPrompt = promptStr.slice(0, Math.round(promptStr.length * typeProgress));
  const cursorClickProgress = interpolate(localSec, [1.85, 2.25], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const isExecuted = localSec >= 2.15;
  const cursorBlink = Math.floor(localFrame / 9) % 2 === 0;

  // Isometric wireframe cube/octahedron rotation offset
  const rotAngle = localSec * 0.85;
  const rx = (x: number, z: number) => x * Math.cos(rotAngle) - z * Math.sin(rotAngle);
  const rz = (x: number, z: number) => x * Math.sin(rotAngle) + z * Math.cos(rotAngle);
  const proj = (x: number, y: number, z: number): [number, number] => {
    const x2 = rx(x, z);
    const z2 = rz(x, z);
    return [210 + x2 * 1.15 - z2 * 0.35, 130 + y * 1.05 + z2 * 0.38];
  };

  const verts3D: [number, number, number][] = [
    [-70, -60, -70],
    [70, -60, -70],
    [70, 60, -70],
    [-70, 60, -70],
    [-70, -60, 70],
    [70, -60, 70],
    [70, 60, 70],
    [-70, 60, 70],
  ];
  const pts = verts3D.map(([x, y, z]) => proj(x, y, z));
  const edges: [number, number][] = [
    [0, 1], [1, 2], [2, 3], [3, 0],
    [4, 5], [5, 6], [6, 7], [7, 4],
    [0, 4], [1, 5], [2, 6], [3, 7],
    [0, 6], [1, 7],
  ];

  const cardPop = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 180, mass: 0.75 },
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28, height: "100%" }}>
      <SceneHeaderStrip
        slotNum={1}
        repoName={scene.repo_name}
        tagline={scene.tagline}
        badgeText={payload.status_metric}
        accent={scene.accent_color}
        theme={theme}
      />

      {/* True 3D CSS Isometric Stage */}
      <div
        style={{
          flex: 1,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          perspective: 1200,
        }}
      >
        <div
          style={{
            width: "88%",
            maxWidth: 790,
            position: "relative",
            transform: `perspective(1200px) rotateX(18deg) rotateY(-14deg) scale(${isoZoom * interpolate(cardPop, [0, 1], [0.92, 1])}) translateY(${floatY}px)`,
            transformStyle: "preserve-3d",
          }}
        >
          {/* Extruded 3D depth backplate */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              transform: "translate(18px, 24px)",
              backgroundColor: `${scene.accent_color}33`,
              border: `2px solid ${scene.accent_color}77`,
              borderRadius: 30,
              filter: "blur(1px)",
            }}
          />

          {/* Main Isometric Viewport Card */}
          <div
            style={{
              position: "relative",
              backgroundColor: "#0B1120",
              border: `2.5px solid ${isExecuted ? scene.accent_color : `${scene.accent_color}88`}`,
              borderRadius: 30,
              padding: "26px 28px",
              boxShadow: `0 34px 70px rgba(0, 0, 0, 0.55), 0 0 ${isExecuted ? 48 : 24}px ${scene.accent_color}44`,
              display: "flex",
              flexDirection: "column",
              gap: 20,
              overflow: "hidden",
            }}
          >
            {/* Isometric Stage Header Bar */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: "50%",
                    backgroundColor: isExecuted ? "#22C55E" : scene.accent_color,
                    boxShadow: `0 0 12px ${isExecuted ? "#22C55E" : scene.accent_color}`,
                  }}
                />
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 18,
                    fontWeight: 900,
                    letterSpacing: 1.2,
                    color: "#E2E8F0",
                  }}
                >
                  {payload.stage_label}
                </span>
              </div>
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 15,
                  fontWeight: 800,
                  color: isExecuted ? "#4ADE80" : "#38BDF8",
                  backgroundColor: isExecuted ? "#052E16" : "#0F172A",
                  border: `1.5px solid ${isExecuted ? "#22C55E88" : "#334155"}`,
                  padding: "6px 14px",
                  borderRadius: 999,
                }}
              >
                {isExecuted ? "MESH ACTIVE" : "SYNCING UI"}
              </span>
            </div>

            {/* Isometric Wireframe Viewport + 3 Floating Module Pills */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1.2fr 0.85fr",
                gap: 20,
                alignItems: "center",
                backgroundColor: "#060A14",
                border: "1.5px solid #1E293B",
                borderRadius: 22,
                padding: "18px 20px",
              }}
            >
              {/* Animated Glowing 3D Wireframe Mesh */}
              <svg width="420" height="270" viewBox="0 0 420 270" style={{ width: "100%", height: "auto" }}>
                {/* Isometric Floor Grid */}
                {[0, 1, 2, 3, 4].map((g) => (
                  <line
                    key={`gx-${g}`}
                    x1={40 + g * 85}
                    y1={225}
                    x2={90 + g * 65}
                    y2={35}
                    stroke="#1E293B"
                    strokeWidth="1.2"
                  />
                ))}
                {[0, 1, 2, 3].map((g) => (
                  <line
                    key={`gy-${g}`}
                    x1={35}
                    y1={55 + g * 50}
                    x2={385}
                    y2={55 + g * 50}
                    stroke="#1E293B"
                    strokeWidth="1.2"
                  />
                ))}

                {/* Rotating 3D Wireframe Edges */}
                {edges.map(([a, b], eIdx) => (
                  <line
                    key={`edge-${eIdx}`}
                    x1={pts[a][0]}
                    y1={pts[a][1]}
                    x2={pts[b][0]}
                    y2={pts[b][1]}
                    stroke={isExecuted ? "#38BDF8" : scene.accent_color}
                    strokeWidth={eIdx >= 12 ? 1.6 : 2.8}
                    strokeOpacity={eIdx >= 12 ? 0.55 : 0.92}
                  />
                ))}

                {/* Glowing Vertices */}
                {pts.map(([px, py], vIdx) => (
                  <circle
                    key={`v-${vIdx}`}
                    cx={px}
                    cy={py}
                    r={isExecuted ? 5.5 + meshPulse * 2 : 4.2}
                    fill="#FFFFFF"
                    stroke={scene.accent_color}
                    strokeWidth="2.5"
                  />
                ))}
              </svg>

              {/* Floating Isometric UI Nodes (illuminate on 55% secondary beat) */}
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {payload.ui_nodes.map((nodeLabel, nIdx) => {
                  const active = isExecuted || localSec > 0.5 + nIdx * 0.45;
                  const nodeMidActive = isMidBeat && (localFrame - midBeatFrame) >= nIdx * 4;
                  const nodeBorder = nodeMidActive
                    ? CRIMSON
                    : active
                    ? scene.accent_color
                    : "#1E293B";
                  return (
                    <div
                      key={`iso-node-${nIdx}`}
                      style={{
                        backgroundColor: nodeMidActive ? "#1A1226" : active ? "#111C33" : "#0B1220",
                        border: `2px solid ${nodeBorder}`,
                        borderRadius: 16,
                        padding: "14px 16px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        boxShadow: nodeMidActive
                          ? `0 10px 28px ${CRIMSON}55, inset 0 0 18px ${CRIMSON}22`
                          : active
                          ? `0 8px 24px ${scene.accent_color}33`
                          : "none",
                        transform: `translateX(${active ? 0 : 10}px) scale(${nodeMidActive ? 1 + 0.03 * midBeatSpring : 1})`,
                      }}
                    >
                      <span
                        style={{
                          fontFamily: '"JetBrains Mono", "Consolas", monospace',
                          fontSize: 18,
                          fontWeight: 800,
                          color: "#F8FAFC",
                        }}
                      >
                        {nodeLabel}
                      </span>
                      <span
                        style={{
                          width: 10,
                          height: 10,
                          borderRadius: "50%",
                          backgroundColor: nodeMidActive ? CRIMSON : active ? "#22C55E" : "#475569",
                          boxShadow: nodeMidActive
                            ? `0 0 ${12 + livePulse * 8}px ${CRIMSON}`
                            : active
                            ? "0 0 10px #22C55E"
                            : "none",
                        }}
                      />
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Live Prompt Cursor Input Bar */}
            <div
              style={{
                position: "relative",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 14,
                backgroundColor: "#0F172A",
                border: `2px solid ${isExecuted ? "#22C55E88" : "#334155"}`,
                borderRadius: 18,
                padding: "16px 20px",
              }}
            >
              <div
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 20,
                  fontWeight: 700,
                  color: "#F8FAFC",
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  flex: 1,
                }}
              >
                <span style={{ color: scene.accent_color, marginRight: 10 }}>&gt;_</span>
                {typedPrompt}
                <span
                  style={{
                    display: "inline-block",
                    width: 10,
                    height: 22,
                    backgroundColor: "#38BDF8",
                    marginLeft: 4,
                    verticalAlign: "middle",
                    opacity: cursorBlink ? 1 : 0.15,
                  }}
                />
              </div>

              <div
                style={{
                  backgroundColor: isMidBeat ? CRIMSON : isExecuted ? "#22C55E" : scene.accent_color,
                  color: "#FFFFFF",
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 17,
                  fontWeight: 900,
                  padding: "10px 18px",
                  borderRadius: 12,
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  boxShadow: isMidBeat
                    ? `0 0 ${Math.round(18 + livePulse * 16)}px ${CRIMSON}`
                    : undefined,
                  transform: `scale(${
                    cursorClickProgress > 0.3 && cursorClickProgress < 0.85
                      ? 0.9
                      : isMidBeat
                      ? 1.0 + 0.05 * livePulse
                      : 1.0
                  })`,
                }}
              >
                {isMidBeat && (
                  <span
                    style={{
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      backgroundColor: "#FFFFFF",
                      opacity: 0.55 + 0.45 * livePulse,
                    }}
                  />
                )}
                {isExecuted || isMidBeat ? "LIVE" : "RUN"}
              </div>

              {/* Animated Mouse Pointer */}
              <svg
                width="30"
                height="34"
                viewBox="0 0 24 28"
                style={{
                  position: "absolute",
                  right: interpolate(cursorClickProgress, [0, 1], [120, 22]),
                  bottom: interpolate(cursorClickProgress, [0, 1], [-14, 4]),
                  opacity: localSec >= 1.65 ? 1 : 0,
                  filter: "drop-shadow(0 4px 10px rgba(0,0,0,0.6))",
                }}
              >
                <polygon points="2,2 2,22 8,16 13,25 16,23 11,14 19,14" fill="#FFFFFF" stroke="#0F172A" strokeWidth="1.5" />
              </svg>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * ARCHETYPE 3: benchmark_race (Scene 3 — Repo #2)
 * Full-canvas Before vs. After Speed/Efficiency Bar Race with live counter
 * + spotlight flash on finish. Zero hardcoded labels/numbers.
 * ==========================================================================*/
const BenchmarkRaceScene: React.FC<SceneProps> = ({
  scene,
  theme,
  localFrame,
  localSec,
  fps,
}) => {
  const rawPayload = scene.visual_payload as BenchmarkRacePayload | undefined;
  const payload: BenchmarkRacePayload =
    rawPayload && rawPayload.kind === "benchmark_race"
      ? rawPayload
      : {
          kind: "benchmark_race",
          metric_title: scene.tagline.toUpperCase(),
          baseline_label: scene.flow_nodes[0] || "Baseline",
          baseline_pct: 28,
          baseline_metric_text: "1.0x",
          repo_label: scene.repo_name,
          repo_metric_start: 0,
          repo_metric_end: 100,
          repo_metric_unit: "%",
          finish_badge: `${formatStars(scene.stars)} ★`,
        };

  const raceProgress = interpolate(localSec, [0.35, 1.95], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const easedRepoPct = 1 - Math.pow(1 - raceProgress, 3);
  const baselineCrawl = interpolate(localSec, [0.35, 2.8], [0, payload.baseline_pct], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const liveMetric = interpolate(
    easedRepoPct,
    [0, 1],
    [payload.repo_metric_start, payload.repo_metric_end]
  );
  const finished = raceProgress >= 0.99;
  const flashOpacity = finished
    ? interpolate(localSec, [1.95, 2.08, 2.45], [0, 0.55, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 0;
  const finishPop = spring({
    frame: Math.max(0, localFrame - Math.round(1.92 * fps)),
    fps,
    config: { damping: 12, stiffness: 260, mass: 0.6 },
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 28, height: "100%" }}>
      <SceneHeaderStrip
        slotNum={2}
        repoName={scene.repo_name}
        tagline={scene.tagline}
        badgeText={scene.license ? scene.license.toUpperCase() : "OPEN SOURCE"}
        accent={scene.accent_color}
        theme={theme}
      />

      {/* Full-Canvas Benchmark Race Arena */}
      <div
        style={{
          flex: 1,
          position: "relative",
          backgroundColor: theme.cardBg,
          border: `2.5px solid ${finished ? scene.accent_color : theme.cardBorder}`,
          borderRadius: 32,
          padding: "36px 34px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: theme.isDark
            ? `0 28px 64px rgba(0, 0, 0, 0.55), 0 0 40px ${scene.accent_color}25`
            : `0 24px 54px rgba(15, 23, 42, 0.10), 0 0 0 6px ${scene.accent_color}12`,
          overflow: "hidden",
        }}
      >
        {/* Spotlight Flash Sweep on Finish */}
        {flashOpacity > 0.01 && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              background: `radial-gradient(circle at 78% 58%, #FFFFFF 0%, ${scene.accent_color}88 38%, transparent 72%)`,
              opacity: flashOpacity,
              pointerEvents: "none",
            }}
          />
        )}

        {/* Arena Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 21,
              fontWeight: 900,
              letterSpacing: 1,
              color: theme.textSecondary,
            }}
          >
            {payload.metric_title}
          </span>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 16,
              fontWeight: 900,
              color: finished ? "#16A34A" : scene.accent_color,
              backgroundColor: finished ? "#DCFCE7" : `${scene.accent_color}18`,
              border: `1.5px solid ${finished ? "#22C55E" : `${scene.accent_color}66`}`,
              padding: "7px 16px",
              borderRadius: 999,
            }}
          >
            {finished ? "100% COMPLETE" : "RACE LIVE"}
          </span>
        </div>

        {/* Track 1: Before / Baseline (Crawling) */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 15,
                  fontWeight: 900,
                  color: "#DC2626",
                  backgroundColor: "#FEE2E2",
                  padding: "4px 12px",
                  borderRadius: 8,
                }}
              >
                BEFORE
              </span>
              <span style={{ fontSize: 28, fontWeight: 800, color: theme.textSecondary }}>
                {payload.baseline_label}
              </span>
            </div>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 28,
                fontWeight: 900,
                color: theme.textSecondary,
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {payload.baseline_metric_text}
            </span>
          </div>

          <div
            style={{
              height: 64,
              backgroundColor: theme.pillBg,
              borderRadius: 18,
              border: `1.5px solid ${theme.hudBorder}`,
              padding: 6,
              position: "relative",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${Math.max(4, baselineCrawl)}%`,
                height: "100%",
                backgroundColor: "#94A3B8",
                borderRadius: 13,
                display: "flex",
                alignItems: "center",
                justifyContent: "flex-end",
                paddingRight: 14,
              }}
            >
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 16,
                  fontWeight: 900,
                  color: "#FFFFFF",
                }}
              >
                {Math.round(baselineCrawl)}%
              </span>
            </div>
          </div>
        </div>

        {/* Track 2: After / Repo #2 (Rocket-Filling to 100%) */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 15,
                  fontWeight: 900,
                  color: "#FFFFFF",
                  backgroundColor: scene.accent_color,
                  padding: "5px 14px",
                  borderRadius: 8,
                  flexShrink: 0,
                }}
              >
                AFTER
              </span>
              <span
                style={{
                  fontSize: 30,
                  fontWeight: 900,
                  color: theme.textPrimary,
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {payload.repo_label}
              </span>
            </div>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 44,
                fontWeight: 950,
                color: scene.accent_color,
                fontVariantNumeric: "tabular-nums",
                flexShrink: 0,
              }}
            >
              {formatMetricNumber(liveMetric, payload.repo_metric_end)}
              {payload.repo_metric_unit}
            </span>
          </div>

          <div
            style={{
              height: 84,
              backgroundColor: theme.isDark ? "#0B1120" : "#E2E8F0",
              borderRadius: 22,
              border: `2.5px solid ${scene.accent_color}88`,
              padding: 7,
              position: "relative",
              overflow: "hidden",
              boxShadow: `0 12px 30px ${scene.accent_color}30`,
            }}
          >
            <div
              style={{
                width: `${Math.max(5, easedRepoPct * 100)}%`,
                height: "100%",
                background: `linear-gradient(90deg, ${scene.accent_color}, #38BDF8)`,
                borderRadius: 16,
                display: "flex",
                alignItems: "center",
                justifyContent: "flex-end",
                paddingRight: 20,
                boxShadow: `0 0 24px ${scene.accent_color}`,
              }}
            >
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 22,
                  fontWeight: 950,
                  color: "#FFFFFF",
                }}
              >
                {Math.round(easedRepoPct * 100)}%
              </span>
            </div>
          </div>
        </div>

        {/* Finish Spotlight Banner */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            backgroundColor: theme.footerBg,
            border: `2px solid ${finished ? scene.accent_color : theme.footerBorder}`,
            borderRadius: 20,
            padding: "20px 24px",
            transform: `scale(${finished ? interpolate(finishPop, [0, 1], [0.94, 1.0]) : 1})`,
          }}
        >
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 22,
              fontWeight: 900,
              color: theme.textPrimary,
            }}
          >
            {payload.finish_badge}
          </span>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 20,
              fontWeight: 900,
              color: finished ? "#22C55E" : scene.accent_color,
            }}
          >
            {finished ? "VERIFIED" : "RUNNING"}
          </span>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * ARCHETYPE 4: node_collapse (Scene 4 — Repo #3)
 * 18 orbiting code/file blocks physically pulled by gravity into 1 glowing
 * compressed core + live before_value -> after_value counter.
 * ==========================================================================*/
const NodeCollapseScene: React.FC<SceneProps> = ({
  scene,
  theme,
  localFrame,
  localSec,
  sceneSpanFrames,
  sceneProgress,
  fps,
}) => {
  const rawPayload = scene.visual_payload as NodeCollapsePayload | undefined;
  const fallbackLabels = Array.from({ length: 18 }, (_, i) => `mod_${i + 1}`);
  const payload: NodeCollapsePayload =
    rawPayload && rawPayload.kind === "node_collapse"
      ? rawPayload
      : {
          kind: "node_collapse",
          stage_title: scene.tagline.toUpperCase(),
          orbit_labels: fallbackLabels,
          core_label: (scene.repo_name.split("/").pop() || "CORE").toUpperCase(),
          before_value: 100,
          after_value: 1,
          unit: "%",
          result_badge: scene.license || "OPEN SOURCE",
        };

  const labels = Array.from({ length: 18 }, (_, i) => payload.orbit_labels[i % payload.orbit_labels.length]);

  // Phase 1 (0..0.55s): orbit out; Phase 2 (0.55..2.35s): gravitational spiral collapse into core
  const collapseProgress = interpolate(localSec, [0.55, 2.35], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const easedCollapse = collapseProgress * collapseProgress * (3 - 2 * collapseProgress);
  const liveMetric = interpolate(
    easedCollapse,
    [0, 1],
    [payload.before_value, payload.after_value]
  );
  const isCollapsed = collapseProgress >= 0.96;

  const corePop = spring({
    frame: Math.max(0, localFrame - Math.round(2.25 * fps)),
    fps,
    config: { damping: 12, stiffness: 250, mass: 0.65 },
  });

  // Secondary 55% mid-scene beat: shockwave ring + efficiency multiplier pill
  const midShockFrame = Math.round(sceneSpanFrames * 0.55);
  const isMidShock = sceneProgress >= 0.55;
  const shockSpring = spring({
    frame: Math.max(0, localFrame - midShockFrame),
    fps,
    config: { damping: 14, stiffness: 180, mass: 0.7 },
  });
  const shockWaveProgress = isMidShock
    ? Math.min(1, (localFrame - midShockFrame) / Math.max(12, Math.round(sceneSpanFrames * 0.35)))
    : 0;
  const efficiencyMultiplier = Math.max(
    2,
    Math.round(payload.before_value / Math.max(0.1, payload.after_value))
  );

  const centerX = 450;
  const centerY = 265;
  const arenaPullScale = interpolate(localFrame, [0, 18], [1.26, 1.0], {
    extrapolateRight: "clamp",
  });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 24, height: "100%" }}>
      <SceneHeaderStrip
        slotNum={3}
        repoName={scene.repo_name}
        tagline={scene.tagline}
        badgeText={payload.result_badge}
        accent={scene.accent_color}
        theme={theme}
      />

      <div
        style={{
          flex: 1,
          position: "relative",
          backgroundColor: "#080D1A",
          border: `2.5px solid ${isCollapsed ? scene.accent_color : `${scene.accent_color}66`}`,
          borderRadius: 32,
          padding: "26px 28px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          overflow: "hidden",
          boxShadow: `0 28px 60px rgba(0, 0, 0, 0.55), 0 0 36px ${scene.accent_color}28`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 19,
              fontWeight: 900,
              color: "#94A3B8",
              letterSpacing: 1.1,
            }}
          >
            {payload.stage_title}
          </span>
          <span
            style={{
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 15,
              fontWeight: 900,
              color: isCollapsed ? "#4ADE80" : "#38BDF8",
              backgroundColor: isCollapsed ? "#052E16" : "#0F172A",
              border: `1.5px solid ${isCollapsed ? "#22C55E88" : "#334155"}`,
              padding: "6px 14px",
              borderRadius: 999,
            }}
          >
            {isCollapsed ? "18 → 1 CORE" : "GRAVITY COLLAPSE"}
          </span>
        </div>

        {/* Gravitational Collapse Field */}
        <div style={{ position: "relative", width: "100%", height: 480, transform: `scale(${arenaPullScale})`, transformOrigin: "center center" }}>
          <svg
            width="844"
            height="480"
            viewBox="0 0 900 530"
            style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
          >
            <circle
              cx={centerX}
              cy={centerY}
              r={235 * (1 - easedCollapse * 0.72)}
              fill="none"
              stroke={scene.accent_color}
              strokeOpacity="0.22"
              strokeWidth="2"
              strokeDasharray="8 8"
            />
            <circle
              cx={centerX}
              cy={centerY}
              r={145 * (1 - easedCollapse * 0.65)}
              fill="none"
              stroke="#38BDF8"
              strokeOpacity="0.26"
              strokeWidth="2"
            />
            {isCollapsed && (
              <circle
                cx={centerX}
                cy={centerY}
                r={105 + corePop * 55}
                fill="none"
                stroke={scene.accent_color}
                strokeOpacity={Math.max(0, 0.75 - corePop * 0.55)}
                strokeWidth="4"
              />
            )}
            {isMidShock && (
              <circle
                cx={centerX}
                cy={centerY}
                r={96 + shockWaveProgress * 220}
                fill="none"
                stroke={CRIMSON}
                strokeOpacity={Math.max(0.08, 0.9 - shockWaveProgress * 0.8)}
                strokeWidth={5 - shockWaveProgress * 2.5}
              />
            )}
          </svg>

          {/* 18 Orbiting Code/File Blocks Pulled Into Core */}
          {labels.map((lbl, idx) => {
            const isOuter = idx < 10;
            const baseR = isOuter ? 268 : 184;
            const baseAngle =
              ((isOuter ? idx / 10 : (idx - 10) / 8) * Math.PI * 2) +
              localSec * (isOuter ? 0.85 : -1.15) +
              easedCollapse * 2.4;
            const r = baseR * (1 - easedCollapse);
            const x = centerX + Math.cos(baseAngle) * r;
            const y = centerY + Math.sin(baseAngle) * (r * 0.82);
            const blockOpacity = Math.max(0, 1 - Math.max(0, (easedCollapse - 0.72) / 0.28));
            const blockScale = 1 - easedCollapse * 0.68;

            return (
              <div
                key={`orbit-${idx}`}
                style={{
                  position: "absolute",
                  left: `${(x / 900) * 100}%`,
                  top: `${(y / 530) * 100}%`,
                  transform: `translate(-50%, -50%) scale(${blockScale})`,
                  opacity: blockOpacity,
                  backgroundColor: "#111C33",
                  border: `1.5px solid ${idx % 2 === 0 ? scene.accent_color : "#38BDF8"}`,
                  borderRadius: 10,
                  padding: "7px 12px",
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 15,
                  fontWeight: 800,
                  color: "#E2E8F0",
                  whiteSpace: "nowrap",
                  boxShadow: `0 6px 18px ${scene.accent_color}33`,
                }}
              >
                {lbl}
              </div>
            );
          })}

          {/* Central Glowing Compressed Core */}
          <div
            style={{
              position: "absolute",
              left: "50%",
              top: "50%",
              transform: `translate(-50%, -50%) scale(${0.78 + easedCollapse * 0.34 + (isCollapsed ? corePop * 0.1 : 0)})`,
              width: 210,
              height: 210,
              borderRadius: "50%",
              background: `radial-gradient(circle, ${scene.accent_color} 0%, #0F172A 78%)`,
              border: `3.5px solid ${isCollapsed ? "#FFFFFF" : scene.accent_color}`,
              boxShadow: `0 0 ${isCollapsed ? 72 : 34}px ${scene.accent_color}`,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
            }}
          >
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 14,
                fontWeight: 800,
                color: "#CBD5E1",
                letterSpacing: 1,
              }}
            >
              CORE
            </span>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 24,
                fontWeight: 950,
                color: "#FFFFFF",
                textAlign: "center",
                padding: "0 12px",
                maxWidth: 190,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              {payload.core_label}
            </span>
          </div>
        </div>

        {/* Live Before -> After Compression Counter */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            backgroundColor: "#0F172A",
            border: `2px solid ${isCollapsed ? "#22C55E88" : "#1E293B"}`,
            borderRadius: 20,
            padding: "18px 26px",
          }}
        >
          <div style={{ display: "flex", alignItems: "baseline", gap: 14 }}>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 28,
                fontWeight: 800,
                color: "#64748B",
                textDecoration: "line-through",
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {formatMetricNumber(payload.before_value, payload.before_value)} {payload.unit}
            </span>
            <span style={{ fontSize: 26, fontWeight: 900, color: scene.accent_color }}>→</span>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 44,
                fontWeight: 950,
                color: isCollapsed ? "#4ADE80" : "#FFFFFF",
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {formatMetricNumber(liveMetric, payload.after_value)} {payload.unit}
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            {isMidShock && (
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 16,
                  fontWeight: 950,
                  color: "#FFFFFF",
                  backgroundColor: CRIMSON,
                  padding: "7px 14px",
                  borderRadius: 999,
                  boxShadow: `0 0 18px ${CRIMSON}88`,
                  transform: `scale(${interpolate(shockSpring, [0, 1], [0.7, 1])})`,
                  opacity: interpolate(shockSpring, [0, 1], [0, 1]),
                }}
              >
                {efficiencyMultiplier}x COMPACT
              </span>
            )}
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 17,
                fontWeight: 900,
                color: isCollapsed ? "#4ADE80" : "#94A3B8",
              }}
            >
              {isCollapsed ? "COMPRESSED" : "PRUNING..."}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
 * ARCHETYPE 5: dm_mockup_cta (Scene 5 — Finale CTA)
 * Clean full-screen iOS/Instagram Comment-to-DM Mockup: comment bar typing
 * "REPO" -> Send -> instant push notification sliding down from top. Zero fake terminal.
 * ==========================================================================*/
const DmMockupCtaScene: React.FC<SceneProps> = ({
  scene,
  allScenes,
  localFrame,
  localSec,
  fps,
}) => {
  const rawPayload = scene.visual_payload as DmMockupCtaPayload | undefined;
  const payload: DmMockupCtaPayload =
    rawPayload && rawPayload.kind === "dm_mockup_cta"
      ? rawPayload
      : {
          kind: "dm_mockup_cta",
          account_handle: "@futuresignal.ai",
          comment_keyword: "REPO",
          dm_sender: "Future Signal AI",
          dm_message: scene.tagline,
          dm_repo_list: allScenes.slice(1, 4).map((s) => s.repo_name),
        };

  const kw = payload.comment_keyword;
  const typeProg = interpolate(localSec, [0.18, 0.82], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const typedKw = kw.slice(0, Math.round(kw.length * typeProg));
  const sendPressed = localSec >= 0.92 && localSec < 1.2;
  const sent = localSec >= 1.05;

  const pushSpring = spring({
    frame: Math.max(0, localFrame - Math.round(1.15 * fps)),
    fps,
    config: { damping: 14, stiffness: 220, mass: 0.7 },
  });
  const pushY = sent ? interpolate(pushSpring, [0, 1], [-150, 0]) : -150;
  const pushOpacity = sent ? interpolate(pushSpring, [0, 1], [0, 1]) : 0;

  return (
    <div
      style={{
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      {/* iOS / Instagram Mobile Frame */}
      <div
        style={{
          width: "100%",
          maxWidth: 790,
          height: 1030,
          maxHeight: "100%",
          backgroundColor: "#0B1120",
          border: `3px solid ${scene.accent_color}88`,
          borderRadius: 48,
          padding: "28px 28px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          position: "relative",
          overflow: "hidden",
          boxShadow: `0 34px 80px rgba(0, 0, 0, 0.65), 0 0 48px ${scene.accent_color}33`,
        }}
      >
        {/* Dynamic Island + Top Status Bar */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 10px" }}>
          <span style={{ fontFamily: '"JetBrains Mono", "Consolas", monospace', fontSize: 18, fontWeight: 800, color: "#E2E8F0" }}>
            9:41
          </span>
          <div style={{ width: 150, height: 34, borderRadius: 999, backgroundColor: "#020617", border: "1.5px solid #1E293B" }} />
          <span style={{ fontFamily: '"JetBrains Mono", "Consolas", monospace', fontSize: 16, fontWeight: 800, color: "#94A3B8" }}>
            5G · 100%
          </span>
        </div>

        {/* Instant iOS Push Notification Sliding Down */}
        <div
          style={{
            position: "absolute",
            top: 86,
            left: 24,
            right: 24,
            transform: `translateY(${pushY}px)`,
            opacity: pushOpacity,
            backgroundColor: "rgba(30, 41, 59, 0.96)",
            border: `2px solid ${scene.accent_color}`,
            borderRadius: 26,
            padding: "18px 22px",
            display: "flex",
            alignItems: "center",
            gap: 16,
            boxShadow: `0 22px 46px rgba(0, 0, 0, 0.55), 0 0 28px ${scene.accent_color}44`,
            zIndex: 10,
          }}
        >
          <div
            style={{
              width: 56,
              height: 56,
              borderRadius: 16,
              backgroundColor: scene.accent_color,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
              fontSize: 22,
              fontWeight: 950,
              color: "#FFFFFF",
              flexShrink: 0,
            }}
          >
            FS
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ fontSize: 20, fontWeight: 900, color: "#FFFFFF" }}>
                {payload.dm_sender}
              </span>
              <span style={{ fontSize: 16, fontWeight: 700, color: "#94A3B8" }}>now</span>
            </div>
            <div style={{ fontSize: 21, fontWeight: 600, color: "#E2E8F0", marginTop: 3 }}>
              {payload.dm_message}
            </div>
          </div>
        </div>

        {/* DM Link Payload Preview */}
        <div
          style={{
            marginTop: 118,
            backgroundColor: "#111827",
            border: "1.5px solid #1F2937",
            borderRadius: 28,
            padding: "24px 24px",
            display: "flex",
            flexDirection: "column",
            gap: 16,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontSize: 22, fontWeight: 900, color: "#F8FAFC" }}>
              {payload.account_handle}
            </span>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 15,
                fontWeight: 900,
                color: sent ? "#4ADE80" : "#38BDF8",
                backgroundColor: sent ? "#052E16" : "#0F172A",
                padding: "6px 14px",
                borderRadius: 999,
              }}
            >
              {sent ? "DM DELIVERED" : "AUTO-DM READY"}
            </span>
          </div>

          {payload.dm_repo_list.map((repo, idx) => (
            <div
              key={`dm-repo-${idx}`}
              style={{
                backgroundColor: "#0B1120",
                border: `1.5px solid ${sent ? `${scene.accent_color}88` : "#1E293B"}`,
                borderRadius: 18,
                padding: "16px 18px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 16,
                    fontWeight: 900,
                    color: "#FFFFFF",
                    backgroundColor: scene.accent_color,
                    padding: "4px 10px",
                    borderRadius: 8,
                  }}
                >
                  0{idx + 1}
                </span>
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 21,
                    fontWeight: 800,
                    color: "#F8FAFC",
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  github.com/{repo}
                </span>
              </div>
              <span
                style={{
                  fontFamily: '"JetBrains Mono", "Consolas", monospace',
                  fontSize: 16,
                  fontWeight: 900,
                  color: sent ? "#22C55E" : "#64748B",
                }}
              >
                {sent ? "SENT" : "QUEUED"}
              </span>
            </div>
          ))}
        </div>

        {/* Animated Comment Bar Typing "REPO" + Send Button */}
        <div
          style={{
            backgroundColor: "#111827",
            border: `2px solid ${sent ? "#22C55E" : "#334155"}`,
            borderRadius: 999,
            padding: "12px 14px 12px 26px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 14,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ fontSize: 22, color: "#94A3B8", fontWeight: 600 }}>Comment:</span>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 28,
                fontWeight: 950,
                color: "#FFFFFF",
                letterSpacing: 1.5,
              }}
            >
              {typedKw}
            </span>
          </div>

          <div
            style={{
              backgroundColor: sent ? "#22C55E" : "#2563EB",
              color: "#FFFFFF",
              fontSize: 22,
              fontWeight: 900,
              padding: "14px 30px",
              borderRadius: 999,
              transform: `scale(${sendPressed ? 0.88 : 1})`,
              boxShadow: `0 10px 24px ${sent ? "#22C55E66" : "#2563EB66"}`,
            }}
          >
            {sent ? "Sent" : "Send"}
          </div>
        </div>
      </div>
    </div>
  );
};

export const TechRepoCard: React.FC<{ timeline: TimelineData }> = ({ timeline }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const scenes = timeline.scenes;

  let activeIdx = scenes.findIndex(
    (sc) => frame >= sc.start_frame && frame < sc.end_frame
  );
  if (activeIdx === -1) {
    activeIdx = frame < (scenes[0]?.start_frame ?? 0) ? 0 : Math.max(0, scenes.length - 1);
  }

  const activeScene: SceneItem = scenes[activeIdx] ?? {
    id: "scene_1",
    is_rehook: true,
    visual_archetype: "kinetic_hook",
    repo_name: timeline.title,
    stars: 0,
    tagline: timeline.cover_headline,
    accent_color: "#2563EB",
    terminal_cmd: "",
    flow_nodes: ["", "", ""],
    shot_direction: DEFAULT_SHOT_DIRECTION,
    start_ms: 0,
    end_ms: 9000,
    start_frame: 0,
    end_frame: 270,
  };

  const archetype: VisualArchetype =
    activeScene.visual_archetype ?? ARCHETYPES[activeIdx % ARCHETYPES.length];
  const shot: ShotDirection = activeScene.shot_direction ?? DEFAULT_SHOT_DIRECTION;
  const theme = getMoodTheme(shot.surface_mood, activeScene.accent_color);
  const prevScene: SceneItem = scenes[Math.max(0, activeIdx - 1)] ?? activeScene;

  const localFrame = Math.max(0, frame - activeScene.start_frame);
  const localSec = localFrame / fps;
  const sceneSpanFrames = Math.max(1, activeScene.end_frame - activeScene.start_frame);
  const sceneProgress = Math.min(1, Math.max(0, localFrame / sceneSpanFrames));

  // Sync impact micro-shake to sub_thump.wav / mech_click.wav trigger frame inside active scene
  const sceneImpactEvent = (timeline.sfx_events ?? []).find(
    (ev) =>
      ev.scene_id === activeScene.id &&
      (ev.sfx_file === "sub_thump.wav" || ev.sfx_file === "mech_click.wav")
  );
  const impactFrame = sceneImpactEvent?.trigger_frame;

  const entryMotion = useDirectedMotion(
    frame,
    activeScene.start_frame,
    shot.entry_physics,
    impactFrame
  );
  const cam = getCameraTransform(shot.camera_move, localFrame, sceneSpanFrames);
  const trans = getTransitionOverlay(shot.transition_in, localFrame, activeIdx === 0);

  // Live animated star counter
  const starProgress = spring({
    frame: localFrame,
    fps,
    config: { damping: 20, stiffness: 110, mass: 0.9 },
  });
  const fromStars = activeIdx === 0 ? activeScene.stars * 0.85 : prevScene.stars;
  const liveStars =
    activeIdx === 0 && frame === 0
      ? activeScene.stars
      : interpolate(starProgress, [0, 1], [fromStars, activeScene.stars]);

  // Active kinetic caption card (strictly inside 1440-1720px)
  const activeCard = timeline.caption_cards.find(
    (c) => frame >= c.start_frame && frame < c.end_frame
  );
  const captionLocalFrame = activeCard ? Math.max(0, frame - activeCard.start_frame) : 0;
  const captionPop = spring({
    frame: captionLocalFrame,
    fps,
    config: { damping: 14, stiffness: 260, mass: 0.55 },
  });

  // Finale CTA Slam Motion (only active on Scene 5)
  const isCtaScene = scenes.length > 0 && activeIdx === scenes.length - 1;
  const ctaMotion = useDirectedMotion(
    frame,
    activeScene.start_frame,
    "slam_settle",
    impactFrame
  );
  const pulse = 0.5 + 0.5 * Math.sin((frame / fps) * Math.PI * 3.0);
  const ringCycle = (localFrame % 36) / 36;
  const currentSec = (frame / fps).toFixed(1);

  const sceneProps: SceneProps = {
    scene: activeScene,
    allScenes: scenes,
    theme,
    localFrame,
    localSec,
    sceneSpanFrames,
    sceneProgress,
    fps,
  };

  return (
    <AbsoluteFill
      style={{
        backgroundColor: theme.bg,
        fontFamily: '"Inter", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif',
        color: theme.textPrimary,
        overflow: "hidden",
      }}
    >
      <Audio src={staticFile("master_audio.wav")} />

      {/* Background Dot Grid */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(${theme.gridDot} 1.6px, transparent 1.6px)`,
          backgroundSize: "30px 30px",
          opacity: theme.isDark ? 0.65 : 0.85,
          transform: `translate(${cam.x * 0.35}px, ${cam.y * 0.35}px) scale(${1 + (cam.scale - 1) * 0.35})`,
        }}
      />

      {/* Ambient Accent Radial Spotlight */}
      <div
        style={{
          position: "absolute",
          top: 220,
          left: "50%",
          width: shot.surface_mood === "spotlight_invert" ? 960 : 820,
          height: shot.surface_mood === "spotlight_invert" ? 960 : 820,
          transform: `translateX(-50%) scale(${cam.scale})`,
          borderRadius: "50%",
          background:
            shot.surface_mood === "spotlight_invert"
              ? `radial-gradient(circle, ${activeScene.accent_color}38 0%, ${activeScene.accent_color}12 40%, transparent 72%)`
              : `radial-gradient(circle, ${activeScene.accent_color}22 0%, transparent 68%)`,
          pointerEvents: "none",
        }}
      />

      {/* ZONE 1: TOP HUD TELEMETRY BAR (y: 90–210px) */}
      <div
        style={{
          position: "absolute",
          top: TOP_HUD_TOP,
          left: SAFE_MARGIN,
          right: SAFE_MARGIN,
          height: TOP_HUD_HEIGHT,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            backgroundColor: theme.hudBg,
            border: `2px solid ${theme.hudBorder}`,
            borderRadius: 22,
            padding: "16px 22px",
            boxShadow: theme.isDark
              ? "0 10px 28px rgba(0, 0, 0, 0.45)"
              : "0 10px 28px rgba(15, 23, 42, 0.06)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                backgroundColor: theme.isDark ? activeScene.accent_color : "#0F172A",
                color: "#F8FAFC",
                padding: "8px 15px",
                borderRadius: 12,
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 19,
                fontWeight: 800,
                letterSpacing: 1.1,
              }}
            >
              <span
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: "50%",
                  backgroundColor: "#22C55E",
                  boxShadow: `0 0 ${8 + pulse * 6}px #22C55E`,
                  display: "inline-block",
                }}
              />
              REAL SPEED
            </div>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 18,
                fontWeight: 700,
                color: theme.textSecondary,
                letterSpacing: 0.8,
              }}
            >
              T+{currentSec}S
            </span>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              backgroundColor: theme.isDark ? "#422006" : "#FEF9C3",
              border: "2px solid #FACC15",
              borderRadius: 12,
              padding: "8px 16px",
              fontFamily: '"JetBrains Mono", "Consolas", monospace',
            }}
          >
            <span style={{ fontSize: 22, color: "#EAB308", lineHeight: 1 }}>★</span>
            <span
              style={{
                fontSize: 22,
                fontWeight: 900,
                color: theme.isDark ? "#FEF08A" : "#713F12",
                fontVariantNumeric: "tabular-nums",
              }}
            >
              {formatStars(liveStars)}
            </span>
          </div>
        </div>
      </div>

      {/* ZONE 1B: OPEN-CLOSE LOOP PROGRESS RAIL (y: 222–278px, minimalist #F4F4F2 track + #E11D48 active node) */}
      <div
        style={{
          position: "absolute",
          top: LOOP_RAIL_TOP,
          left: SAFE_MARGIN,
          right: SAFE_MARGIN,
          height: LOOP_RAIL_HEIGHT,
          backgroundColor: LOOP_TRACK_BG,
          border: "1.5px solid rgba(15, 23, 42, 0.14)",
          borderRadius: 999,
          padding: "0 18px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          boxShadow: "0 8px 20px rgba(15, 23, 42, 0.12)",
          overflow: "hidden",
        }}
      >
        {/* Connecting base track + crimson closed-to-open loop line */}
        <div
          style={{
            position: "absolute",
            left: 58,
            right: 58,
            top: "50%",
            height: 4,
            transform: "translateY(-50%)",
            backgroundColor: "#D6D6D2",
            borderRadius: 999,
          }}
        >
          <div
            style={{
              width: `${
                scenes.length > 1
                  ? Math.min(100, ((activeIdx + sceneProgress) / (scenes.length - 1)) * 100)
                  : 100
              }%`,
              height: "100%",
              backgroundColor: CRIMSON,
              borderRadius: 999,
            }}
          />
        </div>

        {(scenes.length > 0 ? scenes : DEFAULT_LOOP_NODES.map((n, i) => ({ id: `d_${i}`, loop_node: n }))).map(
          (sc, idx) => {
            const label = sc.loop_node ?? DEFAULT_LOOP_NODES[idx % DEFAULT_LOOP_NODES.length];
            const isDone = idx < activeIdx;
            const isActive = idx === activeIdx;
            return (
              <div
                key={`loop-node-${sc.id}-${idx}`}
                style={{
                  position: "relative",
                  zIndex: 2,
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  backgroundColor: isActive ? CRIMSON : isDone ? "#111827" : LOOP_TRACK_BG,
                  color: isActive || isDone ? "#FFFFFF" : "#64748B",
                  border: `2px solid ${isActive ? CRIMSON : isDone ? "#111827" : "#CBD5E1"}`,
                  borderRadius: 999,
                  padding: isActive ? "6px 14px" : "5px 11px",
                  boxShadow: isActive ? `0 0 16px ${CRIMSON}66` : "none",
                }}
              >
                <span
                  style={{
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    backgroundColor: isActive ? "#FFFFFF" : isDone ? CRIMSON : "#94A3B8",
                    display: "inline-block",
                  }}
                />
                <span
                  style={{
                    fontFamily: '"JetBrains Mono", "Consolas", monospace',
                    fontSize: 13,
                    fontWeight: 900,
                    letterSpacing: 0.6,
                    whiteSpace: "nowrap",
                  }}
                >
                  {label}
                </span>
              </div>
            );
          }
        )}
      </div>

      {/* ZONE 2: MAIN STAGE (y: 295–1400px, strictly clipped inside 90px safe margins) */}
      <div
        style={{
          position: "absolute",
          top: STAGE_TOP,
          left: SAFE_MARGIN,
          right: SAFE_MARGIN,
          height: STAGE_HEIGHT,
          overflow: "hidden",
          borderRadius: 28,
        }}
      >
        <div
          style={{
            width: "100%",
            height: "100%",
            opacity: entryMotion.opacity,
            transform: `perspective(1200px) translate(${cam.x + entryMotion.translateX}px, ${cam.y + entryMotion.translateY}px) scale(${cam.scale * trans.scale * entryMotion.scale}) scaleX(${trans.scaleX * entryMotion.scaleX}) scaleY(${entryMotion.scaleY}) rotateY(${cam.rotateYDeg + trans.rotateYDeg}deg) rotateX(${cam.rotateXDeg}deg) rotateZ(${cam.rotateZDeg}deg)`,
            transformOrigin: "center center",
            filter:
              trans.blurPx + entryMotion.blurPx > 0.2
                ? `blur(${(trans.blurPx + entryMotion.blurPx).toFixed(1)}px)`
                : undefined,
          }}
        >
          {archetype === "kinetic_hook" && <KineticHookScene {...sceneProps} />}
          {archetype === "isometric_demo" && <IsometricDemoScene {...sceneProps} />}
          {archetype === "benchmark_race" && <BenchmarkRaceScene {...sceneProps} />}
          {archetype === "node_collapse" && <NodeCollapseScene {...sceneProps} />}
          {archetype === "dm_mockup_cta" && <DmMockupCtaScene {...sceneProps} />}
        </div>
      </div>

      {/* Transition Flash Overlay */}
      {trans.flashOpacity > 0.01 && (
        <AbsoluteFill
          style={{
            backgroundColor:
              shot.transition_in === "flash_cut" ? "#FFFFFF" : activeScene.accent_color,
            opacity: trans.flashOpacity,
            pointerEvents: "none",
          }}
        />
      )}

      {/* ZONE 3: KINETIC CAPTIONS SAFE ZONE (strictly 1440–1720px inside 90px safe margins) */}
      <div
        style={{
          position: "absolute",
          top: CAPTION_ZONE_TOP,
          left: SAFE_MARGIN,
          right: SAFE_MARGIN,
          height: CAPTION_ZONE_HEIGHT,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        {activeCard && (
          <div
            style={{
              display: "inline-flex",
              flexWrap: "wrap",
              justifyContent: "center",
              alignItems: "center",
              gap: 14,
              maxWidth: 900,
              backgroundColor: "rgba(15, 23, 42, 0.95)",
              border: theme.isDark
                ? `2px solid ${activeScene.accent_color}88`
                : "2px solid rgba(255,255,255,0.12)",
              padding: "18px 28px",
              borderRadius: 24,
              boxShadow: "0 18px 42px rgba(15, 23, 42, 0.34)",
              transform: `scale(${interpolate(captionPop, [0, 1], [0.9, 1.0])})`,
            }}
          >
            {(() => {
              const crimsonIdx = (() => {
                if (activeCard.crimson_word) {
                  const byIdx = activeCard.words[activeCard.highlight_index];
                  if (byIdx && byIdx.word === activeCard.crimson_word) {
                    return activeCard.highlight_index;
                  }
                  const found = activeCard.words.findIndex(
                    (cw) => cw.word === activeCard.crimson_word
                  );
                  if (found >= 0) {
                    return found;
                  }
                }
                return activeCard.highlight_index;
              })();
              return activeCard.words.map((w, wIdx) => {
                const isHighlighted = wIdx === crimsonIdx;
                return (
                  <span
                    key={`${activeCard.start_frame}-${wIdx}`}
                    style={{
                      fontSize: 46,
                      fontWeight: 900,
                      lineHeight: 1.1,
                      letterSpacing: -0.5,
                      color: isHighlighted ? "#FFFFFF" : "#E2E8F0",
                      backgroundColor: isHighlighted ? CRIMSON : "transparent",
                      padding: isHighlighted ? "6px 16px" : "6px 4px",
                      borderRadius: 14,
                      boxShadow: isHighlighted ? `0 6px 20px ${CRIMSON}66` : undefined,
                    }}
                  >
                    {w.word}
                  </span>
                );
              });
            })()}
          </div>
        )}
      </div>

      {/* ZONE 4: FINALE CTA SLAM (Hidden on Scenes 1-4; slams ONLY on Scene 5 inside 1735–1845px) */}
      {isCtaScene && (
        <div
          style={{
            position: "absolute",
            top: CTA_ZONE_TOP,
            left: SAFE_MARGIN,
            right: SAFE_MARGIN,
            height: CTA_ZONE_HEIGHT,
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            transform: `translate(${ctaMotion.translateX}px, ${ctaMotion.translateY}px) scale(${ctaMotion.scale * (1 + 0.03 * pulse)})`,
            opacity: ctaMotion.opacity,
          }}
        >
          <div
            style={{
              position: "absolute",
              width: 480,
              height: 86,
              borderRadius: 999,
              border: `3px solid ${activeScene.accent_color}`,
              transform: `scale(${1 + ringCycle * 0.2}, ${1 + ringCycle * 0.35})`,
              opacity: 0.75 * (1 - ringCycle),
              pointerEvents: "none",
            }}
          />

          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 14,
              backgroundColor: activeScene.accent_color,
              color: "#FFFFFF",
              padding: "18px 36px",
              borderRadius: 999,
              border: "2.5px solid #FFFFFF66",
              boxShadow: `0 0 ${Math.round(32 * (0.85 + 0.15 * pulse))}px ${activeScene.accent_color}AA, 0 14px 30px rgba(0, 0, 0, 0.35)`,
            }}
          >
            <span
              style={{
                width: 14,
                height: 14,
                borderRadius: "50%",
                backgroundColor: "#38BDF8",
                boxShadow: "0 0 12px #38BDF8",
              }}
            />
            <span style={{ fontSize: 30, fontWeight: 900, letterSpacing: 0.6 }}>
              Comment REPO
            </span>
            <span
              style={{
                fontFamily: '"JetBrains Mono", "Consolas", monospace',
                fontSize: 19,
                fontWeight: 700,
                color: "#F8FAFC",
              }}
            >
              FOR LINKS
            </span>
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
