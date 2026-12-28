// Generated from contracts/ by npm run gen. Do not edit.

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
