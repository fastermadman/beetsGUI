/** The key that does the same as the control it sits in. */
export function Keycap({ name }: { name: string }) {
  return <kbd class="keycap">{name}</kbd>
}
