import { renderToString } from "react-dom/server";
import PublicSite from "./site";

export function render(path: string) {
  return renderToString(<PublicSite path={path} />);
}
