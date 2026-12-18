import { useEffect, useState } from "react";
import { useCominviInteractions } from "./hooks/useCominviInteractions";
import { Section01Part } from "./components/sections/Section01Part";
import { Section02Hero } from "./components/sections/Section02Hero";
import { Section03AboutUs } from "./components/sections/Section03AboutUs";
import { Section04OurServices } from "./components/sections/Section04OurServices";
import { Section05MineralsWeExtract } from "./components/sections/Section05MineralsWeExtract";
import { Section06SafetyPolicy } from "./components/sections/Section06SafetyPolicy";
import { Section07Technology } from "./components/sections/Section07Technology";
import { Section08MotorGrader } from "./components/sections/Section08MotorGrader";
import { Section09Part } from "./components/sections/Section09Part";
import { Section10OurTeam } from "./components/sections/Section10OurTeam";
import { Section11OurPartners } from "./components/sections/Section11OurPartners";
import { Section12Part } from "./components/sections/Section12Part";
import { Section13Part } from "./components/sections/Section13Part";
import { Section14Part } from "./components/sections/Section14Part";
import { Section15Part } from "./components/sections/Section15Part";
import { Section16Part } from "./components/sections/Section16Part";
import { RoutePage, ROUTES } from "./components/RoutePage";
import { ModelsControlCenter } from "./components/models/ModelsControlCenter";
import { CesiumMiningMap } from "./components/map/CesiumMiningMap";

const BASE_SCROLL_TICKS = Array.from({ length: 361 });

function normalizePath(pathname: string): string {
  const cleaned = pathname.replace(/\/+$/, "").toLowerCase() || "/";
  return cleaned;
}

export default function App() {
  const [pathname, setPathname] = useState<string>(() =>
    normalizePath(window.location.pathname)
  );

  useCominviInteractions(pathname);

  useEffect(() => {
    const onPopState = () => {
      setPathname(normalizePath(window.location.pathname));
    };

    const onDocumentClick = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
        return;
      }
      const anchor = (e.target as HTMLElement | null)?.closest("a");
      if (!anchor) return;
      const href = anchor.getAttribute("href");
      if (!href || !href.startsWith("/")) return;

      const targetPath = normalizePath(href);
      e.preventDefault();
      if (targetPath !== pathname) {
        window.history.pushState({}, "", targetPath);
        setPathname(targetPath);
      } else {
        document.documentElement.setAttribute("data-menu-open", "false");
        document.querySelector<HTMLElement>(".page-wrap")?.scrollTo({ top: 0, behavior: "smooth" });
      }
    };

    window.addEventListener("popstate", onPopState);
    document.addEventListener("click", onDocumentClick);
    return () => {
      window.removeEventListener("popstate", onPopState);
      document.removeEventListener("click", onDocumentClick);
    };
  }, [pathname]);

  const activeRoute = ROUTES[pathname];
  const currentLabel = activeRoute ? activeRoute.label : "Home";
  const namespace = activeRoute ? activeRoute.namespace : "home";

  return (
    <>
      <Section01Part currentPath={activeRoute ? activeRoute.path : "/"} currentLabel={currentLabel} />
      <div className="page-wrap lenis" data-barba-namespace={namespace}>
        <main className="content-wrap">
          {pathname === "/models" ? (
            <ModelsControlCenter />
          ) : pathname === "/map" ? (
            <CesiumMiningMap />
          ) : activeRoute ? (
            <RoutePage route={activeRoute} />
          ) : (
            <>
              <Section02Hero />
              <Section03AboutUs />
              <Section04OurServices />
              <div bg="white" className="section_minerals" style={{ position: "relative", zIndex: 0 }}>
                <div fc-image-scrubbing="component" className="minerals-stage">
                  <Section05MineralsWeExtract />
                </div>
              </div>
              <Section06SafetyPolicy />
              <div bg="white" className="section_technology">
                <Section07Technology />
                <Section08MotorGrader />
                <Section09Part />
              </div>
              <Section10OurTeam />
              <div bg="white" className="section_partners">
                <Section11OurPartners />
                <Section12Part />
                <div className="content is-12-col is-base">
                  <div className="content_column scroll-indicator" style={{ height: "2917px" }}>
                    <div className="scroll-indicator">
                      <div className="scroll-tick is-xxl" />
                      <div className="scroll-tick is-xl" />
                      <div className="scroll-tick is-l" />
                      <div className="scroll-tick is-m" />
                      {BASE_SCROLL_TICKS.map((_, i) => (
                        <div key={i} className="scroll-tick" />
                      ))}
                    </div>
                  </div>
                  <Section13Part />
                  <div className="content_column scroll-indicator" style={{ height: "2917px" }}>
                    <div className="scroll-indicator is-right">
                      <div className="scroll-tick is-xxl" />
                      <div className="scroll-tick is-xl" />
                      <div className="scroll-tick is-l" />
                      <div className="scroll-tick is-m" />
                      {BASE_SCROLL_TICKS.map((_, i) => (
                        <div key={i} className="scroll-tick" />
                      ))}
                    </div>
                  </div>
                </div>
              </div>
              <Section14Part />
            </>
          )}
          <Section15Part />
        </main>
      </div>
      <Section16Part />
    </>
  );
}
