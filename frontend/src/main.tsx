import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import { Loading, RouteBoundary } from "./components/components";
import PublicSite from "./features/public/site";
import "./styles/styles.css";

const Account = lazy(() => import("./features/account/page"));
const Demo = lazy(() => import("./layouts/shell").then(({ App }) => ({ default: App })));
const path = location.pathname.replace(/\/$/, "") || "/";
const isWorkspace = () => path === "/" && location.hash.startsWith("#/");
const isAccount = () => path === "/" && /^#\/(login$|register$|app(?:\/|$))/.test(location.hash);

function Root() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const changed = () => setHash(location.hash);
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  if (path === "/" && hash.startsWith("#/")) {
    const accountRoute = isAccount();
    return <RouteBoundary key={accountRoute ? "account" : "demo"}>
      <Suspense fallback={<Loading />}>{accountRoute ? <Account /> : <Demo />}</Suspense>
    </RouteBoundary>;
  }
  return <PublicSite path={path} />;
}

const root = document.getElementById("root")!;
if (!isWorkspace() && root.dataset.path === path) hydrateRoot(root, <Root />);
else createRoot(root).render(<Root />);
