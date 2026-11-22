/**
 * Move an element to the end of <body>. The panel is `position: fixed`, which is only relative to the window when no
 * ancestor is transformed, and the phone sheet makes the shell `inert` without making itself inert.
 */
export function portal(node: HTMLElement): { destroy(): void } {
  document.body.appendChild(node);
  return { destroy: () => node.remove() };
}
