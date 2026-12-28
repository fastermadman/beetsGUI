// Generated from contracts/ by npm run gen. Do not edit.

/**
 * What the page asks of the sound engine (engine/decks), one text message each.
 */
export type EngineCommand =
  | {
      do: "load";
      deck: number;
      path: string;
      /**
       * as tagged, 0 when unknown
       */
      bpm: number;
    }
  | {
      /**
       * play also pauses; cue goes back and waits, or marks the place when the deck stands still
       */
      do: "play" | "cue";
      deck: number;
    }
  | {
      /**
       * loop 0 turns it off; a jump backwards is negative
       */
      do: "loop" | "jump";
      deck: number;
      beats: number;
    }
  | {
      do: "nudge";
      deck: number;
      ms: number;
    }
  | {
      do: "tempo";
      deck: number;
      /**
       * 1.04 is 4 % faster
       */
      tempo: number;
    }
  | {
      /**
       * snap: loops and jumps start on a beat. through: key lock hears a loop as one long sound
       */
      do: "key_lock" | "snap" | "through";
      on: boolean;
    }
  | {
      /**
       * start the figures again
       */
      do: "clear";
    };

/**
 * What the sound engine tells the page: when something changes, and once a second. In between, the page works out the place itself. A binary message is a deck's number in one byte, then its waveform (waveform.md).
 */
export interface EngineState {
  decks: EngineDeck[];
  sound: EngineSound;
  key_lock: boolean;
  snap: boolean;
  through: boolean;
}
export interface EngineDeck {
  /**
   * the file on the deck, or on its way
   */
  path: string | null;
  loading: boolean;
  /**
   * why the file could not be loaded
   */
  failed: string | null;
  /**
   * seconds
   */
  length: number;
  /**
   * seconds into the track heard at this moment
   */
  at: number;
  playing: boolean;
  /**
   * 1.04 is 4 % faster
   */
  tempo: number;
  /**
   * measured in the track, before tempo
   */
  bpm: number | null;
  /**
   * seconds; null when no loop is on
   */
  loop_from: number | null;
  /**
   * seconds
   */
  loop_to: number | null;
  /**
   * size of the loop, or of the last one
   */
  loop_beats: number;
  /**
   * seconds
   */
  cue: number;
}
export interface EngineSound {
  device: string;
  /**
   * Hz
   */
  rate: number;
  /**
   * frames
   */
  buffer: number;
  /**
   * since the figures began
   */
  seconds: number;
  /**
   * ms the slowest buffer took
   */
  slowest: number;
  /**
   * buffers that took over half their time
   */
  slow: number;
  /**
   * times the sound card got nothing to play
   */
  dropouts: number;
  /**
   * changes of place made ready with key lock on
   */
  ready: number;
  /**
   * ms
   */
  ready_slowest: number;
  /**
   * changes that took over 2.9 ms to make ready
   */
  ready_slow: number;
  /**
   * changes that came after their moment
   */
  late: number;
  /**
   * times the pitch followed the tempo because key lock was late
   */
  missing: number;
}

/**
 * A background job as /jobs/current reports it. Each kind may add its own fields.
 */
export interface Job {
  id: string;
  kind: string;
  aborting: boolean;
  /**
   * kind of the job it waits for
   */
  queued_behind: string | null;
}

/**
 * One track as the server sends it. Further beets fields may come along; these are the ones screens may rely on.
 */
export interface Track {
  id: number;
  /**
   * null for a single track
   */
  album_id: number | null;
  title: string;
  artist: string;
  album: string;
  albumartist: string;
  /**
   * seconds
   */
  length: number;
  /**
   * 0 when unknown
   */
  bpm: number;
  /**
   * as tagged; null or empty when unknown
   */
  initial_key: string | null;
  format: string;
  disc: number | null;
  track: number | null;
  /**
   * 1 to 5; null when nobody has said. Only /library/rows sends it
   */
  energy?: number | null;
  /**
   * true when you set it yourself
   */
  energy_yours?: boolean;
  /**
   * initial_key as a Camelot code such as 8A; null when unknown or unreadable
   */
  camelot: string | null;
}
