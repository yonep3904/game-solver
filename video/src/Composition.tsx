/** 動画コンポジションの定義。 */
import { type CalculateMetadataFunction, Composition } from "remotion";

type Props = Record<string, unknown>;

/** コンポジションのメタデータを計算する。 */
const calculateMetadata: CalculateMetadataFunction<Props> = () => {
  return {};
};

/** コンポジションを登録する。 */
export const MyComposition = () => {
  return (
    <Composition
      id="MyComp"
      component={MyComponent}
      durationInFrames={60}
      fps={30}
      width={1280}
      height={720}
      calculateMetadata={calculateMetadata}
    />
  );
};

/** 各フレームの内容を描画する。 */
export const MyComponent: React.FC<Props> = () => {
  return null;
};
