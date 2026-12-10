export type CameraMove =
  | "snap_push"
  | "whip_left"
  | "whip_right"
  | "dolly_pull"
  | "impact_shake";

export type EntryPhysics =
  | "anticipation_overshoot"
  | "whip_smear"
  | "slam_settle";

export type SurfaceMood =
  | "apple_light"
  | "spotlight_invert"
  | "terminal_dark";

export type FocalTarget =
  | "header"
  | "terminal"
  | "flow_nodes"
  | "cta";

export type TransitionIn =
  | "whip_cut"
  | "zoom_through"
  | "flash_cut";

export type VisualArchetype =
  | "kinetic_hook"
  | "isometric_demo"
  | "benchmark_race"
  | "node_collapse"
  | "dm_mockup_cta";

export interface KineticHookPayload {
  kind: "kinetic_hook";
  kinetic_words: string[];
  shatter_pills: string[];
  sub_badge: string;
}

export interface IsometricDemoPayload {
  kind: "isometric_demo";
  stage_label: string;
  prompt_text: string;
  ui_nodes: [string, string, string];
  status_metric: string;
}

export interface BenchmarkRacePayload {
  kind: "benchmark_race";
  metric_title: string;
  baseline_label: string;
  baseline_pct: number;
  baseline_metric_text: string;
  repo_label: string;
  repo_metric_start: number;
  repo_metric_end: number;
  repo_metric_unit: string;
  finish_badge: string;
}

export interface NodeCollapsePayload {
  kind: "node_collapse";
  stage_title: string;
  orbit_labels: string[];
  core_label: string;
  before_value: number;
  after_value: number;
  unit: string;
  result_badge: string;
}

export interface DmMockupCtaPayload {
  kind: "dm_mockup_cta";
  account_handle: string;
  comment_keyword: string;
  dm_sender: string;
  dm_message: string;
  dm_repo_list: string[];
}

export type VisualPayload =
  | KineticHookPayload
  | IsometricDemoPayload
  | BenchmarkRacePayload
  | NodeCollapsePayload
  | DmMockupCtaPayload;

export interface ShotDirection {
  camera_move: CameraMove;
  entry_physics: EntryPhysics;
  surface_mood: SurfaceMood;
  focal_target: FocalTarget;
  transition_in: TransitionIn;
}

export interface SfxEvent {
  scene_id: string;
  keyword: string;
  sfx_file: string;
  offset_ms: number;
  word_start_ms: number;
  trigger_ms: number;
  trigger_frame: number;
}

export interface SceneItem {
  id: string;
  is_rehook: boolean;
  loop_node?: string;
  visual_archetype?: VisualArchetype;
  visual_payload?: VisualPayload;
  repo_name: string;
  stars: number;
  license?: string;
  tagline: string;
  accent_color: string;
  terminal_cmd: string;
  flow_nodes: [string, string, string];
  shot_direction: ShotDirection;
  start_ms: number;
  end_ms: number;
  start_frame: number;
  end_frame: number;
}

export interface CaptionWord {
  word: string;
  start_ms: number;
  end_ms: number;
}

export interface CaptionCard {
  scene_id: string;
  accent_color: string;
  text: string;
  highlight_index: number;
  highlight_word: string;
  crimson_word?: string;
  start_ms: number;
  end_ms: number;
  start_frame: number;
  end_frame: number;
  words: CaptionWord[];
}

export interface PlatformCopy {
  yt_title: string;
  yt_description: string;
  yt_tags: string[];
  yt_pinned_comment: string;
  ig_caption: string;
  encore_alt_caption: string;
}

export interface TimelineData {
  fps: number;
  width: number;
  height: number;
  total_duration_ms: number;
  total_frames: number;
  voice: string;
  audio_lufs: number;
  audio_true_peak_db: number;
  title: string;
  cover_headline: string;
  pinned_comment: string;
  platform_copy?: PlatformCopy;
  audio_path: string;
  scenes: SceneItem[];
  caption_cards: CaptionCard[];
  sfx_events?: SfxEvent[];
}
