// Shared type definitions for the DirectorAI Editor

export interface ClipData {
  id: string;
  trackId: string;
  startPx: number;
  widthPx: number;
  title: string;
  type: 'video' | 'audio';
  /** Local media URL for playback, optional */
  mediaUrl?: string;
  /** Source plugin name e.g. "pexels", "youtube" */
  source_name?: string;
  /** Pixel height of original video e.g. 1080 */
  height?: number;
  /** Width of original video */
  width?: number;
  /** Duration in real seconds (not px) */
  duration_seconds?: number;
}

export interface TrackData {
  id: string;
  type: 'video' | 'audio';
  name: string;
}

export type PipelineStatus =
  | 'idle'
  | 'initializing'
  | 'transcribing_audio'
  | 'initialized'
  | 'analyzing'
  | 'planning'
  | 'aligning_audio'
  | 'phase_1_completed'
  | 'audio_uploaded'
  | 'searching'
  | 'awaiting_review'
  | 'downloading'
  | 'clips_trimmed'
  | 'timeline_built'
  | 'rendering'
  | 'completed'
  | 'failed'
  | 'not_found';

export interface DownloadFileProgress {
  candidate_id: string;
  title?: string;
  status: 'pending' | 'downloading' | 'merging' | 'complete' | 'cached' | 'failed';
  percent?: number;
  total_mb?: number;
  speed_kbs?: number;
  eta_seconds?: number;
}

export interface ProjectStatusResponse {
  status: PipelineStatus;
  data?: {
    script?: { raw_text: string };
    error?: string;
    current_search?: string;
    clips_downloaded?: number;
    clips_total?: number;
    download_progress?: DownloadFileProgress[];
    render_path?: string;
    beats?: Array<{
      id: string;
      narrative_text: string;
      visual_concept: string;
      start_time?: number;
      end_time?: number;
    }>;
    selected_clips?: Record<string, {
      id: string;
      title: string;
      duration_seconds: number;
      source_name?: string;
      width?: number;
      height?: number;
    }>;
    missing_clips?: Array<{
      beat_id?: string;
      id?: string;
      visual_concept?: string;
      title?: string;
    }>;
  };
}
