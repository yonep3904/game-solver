/** Remotion が配信する静的素材の存在確認。 */

import { getStaticFiles } from "remotion";

/** public/ 内の指定ファイルが存在するかを確認する。 */
export function hasAsset(path: string): boolean {
  return getStaticFiles().some((file) => file.name === path);
}

/** public/ 内の指定ファイルの URL を取得する。 */
export function requireAsset(path: string): string {
  const file = getStaticFiles().find((file) => file.name === path);

  if (!file) {
    throw new Error(
      `Missing asset: ${path}. Generate the capture assets first.`,
    );
  }

  if (file.sizeInBytes === 0) {
    throw new Error(`Empty asset: ${path}.`);
  }

  return file.src;
}
