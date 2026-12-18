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

const BASE_SCROLL_TICKS = Array.from({ length: 361 });

export default function App() {
  useCominviInteractions();

  return (
    <>
      <Section01Part />
      <div className="page-wrap lenis" data-barba-namespace="home">
        <main className="content-wrap">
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
          <Section15Part />
        </main>
      </div>
      <Section16Part />
    </>
  );
}
