import { Composition } from "remotion";
import { TeachingScene } from "./Teaching";

export const RemotionRoot = () => (
  <Composition
    id="SectionScene"
    component={TeachingScene}
    width={854}
    height={480}
    fps={15}
    durationInFrames={150}
    defaultProps={{}}
  />
);
