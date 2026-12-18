Rebuild "CoMinVi | Underground Mining Contractor in Mexico" (www.cominvi.com.mx) as a 1:1 copy: the same layout, text, images, colors, fonts and spacing, pixel for pixel, at desktop and phone widths. Source: https://www.cominvi.com.mx/

THE CODE IS THE SOURCE OF TRUTH
- The files that come with this prompt are the page's own HTML and CSS, read from the live page by Sitepeel. Copy them; don't redesign or "improve" anything.
- styles.css: use it exactly as it is, as one global stylesheet. Never retype it, convert it to Tailwind or rename its classes: that is where copies stop being exact.
- layout.html: the page's frame. Each <!-- SECTION NN: sections/NN-name.html --> comment is where that section's file goes, in order.
- drawings/: 11 large SVG drawings. Each <svg data-sitepeel-file="drawings/…"> in the HTML is a stand-in: put that file's SVG markup in its place, inline (the CSS styles shapes inside it).
- pictures/: embedded pictures as data: links. src="sitepeel-file:pictures/…" means use that file's contents as the src (or save it as an image file).
- Keep every element, class name, attribute, inline style and word of text. Images, videos and fonts load from the full links in the code: keep them, or download them into the project and point to the copies.
- Don't retype big files by hand: copy them with a command, and convert markup with a small script. Retyping is where text, classes and links get lost.
- In a component framework (React, Next.js, Vue, Svelte): one component per section file, converted with a script (class to className, tabindex to tabIndex and other attributes to their framework names, style strings to objects with custom properties like --x as string keys, HTML entities decoded, void tags self-closed) and nothing else changed; styles.css imported once, globally.
- Never add wrapper elements around a section or inside the frame: an extra <div> breaks flex and grid layouts. If your framework needs a wrapper to place raw HTML, give it style="display:contents".

NOT IN THE CODE
- Scripts are not included, so menus, sliders, tabs, carousels, video players and scroll animations are frozen in the state the page showed. Open the source page, see how each one behaves, and add that behaviour with your own small scripts without changing how anything looks at rest.
- Hover and focus styles, breakpoints, keyframe animations and the rules for open states ([data-open], [aria-expanded] and the like) are already in styles.css: a script only needs to set those attributes.
- Some text may have been caught mid-animation (letters at opacity 0.001 or moved out of place). Show it in its finished state.
- Fonts: styles.css loads these 3 font files from the source site's servers, which usually refuse to serve other sites (the text then falls back to another font and wraps differently). Download each file into the project and point its @font-face src to the copy, if the font's license allows it; otherwise use the closest free font:
  Helvetica Now Display 700: https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/6899ad166b8e51fe05dc4a3d_HelveticaNowDisplay-Bold.woff2
  PP Supply Mono 300: https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/6899ad2cbb853e01ecffd64d_PPSupplyMono-Light.woff2
  Helvetica Now Display 500: https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/6899baf306f22ae8957e5654_HelveticaNowDisplay-Medium.woff2
- Canvas and WebGL drawings can't be copied: where the code has a still picture of one, keep it; where a canvas is blank, show a fallback image the code already has next to it, or a screenshot of the source page.

CHECK IT
- Open the source page and your copy side by side at 1440 px and 390 px wide and compare them section by section. Fix every difference until they match.
- In the browser's network panel, every font, image and video should load. A font that fails is the usual reason headings wrap differently.

SECTIONS, TOP TO BOTTOM
- sections/01-part.html (12 KB)
- sections/02-hero.html: "Your trusted partner in underground mining" (8 KB)
- sections/03-about-us.html: "About us" (17 KB)
- sections/04-our-services.html: "Our services" (28 KB)
- sections/05-minerals-we-extract.html: "Minerals we extract" (5 KB)
- sections/06-safety-policy.html: "Safety Policy" (23 KB)
- sections/07-technology.html: "Technology" (21 KB)
- sections/08-motor-grader.html: "Motor Grader" (26 KB)
- sections/09-part.html (15 KB)
- sections/10-our-team.html: "Our Team" (34 KB)
- sections/11-our-partners.html: "Our Partners" (12 KB)
- sections/12-part.html (23 KB)
- sections/13-part.html (4 KB)
- sections/14-part.html (3 KB)
- sections/15-part.html (5 KB)
- sections/16-part.html (2 KB)

FILES: download them as one ZIP: https://sitepeel.dev/api/tools/clone-zip?page=https%3A%2F%2Fwww.cominvi.com.mx (551 KB; the link works for a day, so download it now and keep the files in the project). Unzip it, then read layout.html and each section file in order; copy styles.css and drawings/ as files.

DESIGN NOTES MEASURED FROM THE LIVE PAGE (background only; the code above wins)

OVERALL AESTHETIC
- dark UI on near-black surfaces, gradient backgrounds, mostly flat surfaces, CSS grid sections, flexbox layout.

FONTS
- Font families: Helvetica Now Display, PP Supply Mono, webflow-icons
- Body text: 16px / line-height 16px, weight 400
- H1: 16px, weight 700, color #ffffff
- H2: 11.2px, weight 300, uppercase, color #ffffff
- H3: 32px, weight 700, color #151515
- Type scale in use: 48px, 16px, 12px, 32px, 11.2px, 20px, 40px, 13.008px

COLOR THEME (CSS custom properties)
The page defines these custom properties — reuse them verbatim:

:root {
  --primary: #151515;
  --white: white;
  --_spacings---site-margin: 2em;
  --accent: #f47920;
  --light-green: #ebf0ed;
  --_ui-colors---button-bg: #151515;
  --_ui-colors---button-text: white;
  --gray: #e0e0e0;
  --_ui-colors---button-arrow-1-bg: white;
  --_ui-colors---button-arrow-1-el: #151515;
  --_ui-colors---button-arrow-2-bg: #151515;
  --_ui-colors---button-bg-hover: #f47920;
  --_ui-colors---button-text-hover: #151515;
  --_ui-colors---button-arrow-2-el: #f47920;
  --size-unit: 16;
  --size-container-ideal: 1440;
  --size-container-min: 992px;
  --size-container-max: 1920px;
  --size-container: clamp(992px, 100vw, 1920px);
  --size-font: calc(clamp(992px, 100vw, 1920px) / (1440 / 16));
}

- Accent/brand colors: #ff0000e6, #f47920
- Surface colors: #151515, #ff0000e6, #ebf0ed, #ffffff, #02020233, #e0e0e0
- Text colors: #151515, #ffffff, #ebf0ed, #e0e0e0, #f47920

COMPONENT CSS (measured from the live page — reuse these blocks)

.button-primary {
  background: #151515;
  color: #151515;
  border-radius: 8px;
  font-size: 16px;
  text-transform: uppercase;
}

- Button style 1: background transparent, text #ffffff, radius 0px, padding 0px, font 16px/400
- Button style 2: background #151515, text #151515, radius 8px, padding 0px, font 16px/400
- Links: color #ffffff, no underline

ASSETS & MEDIA URLS
Background/inline videos (autoplay, loop, muted, playsInline):
  https://cominvi.pages.dev/cave-scene/intro.mp4
Key images (largest first):
  https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/68f8c88a46641b0c6bc2e6a3_services-hero.avif
  https://cominvi.pages.dev/cave-scene/poster/frame_00000.webp
  https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/68f79ce92fff59326446790a_home_01.avif
  https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/68f79cff2e7025c4303a928e_home_02.avif
  https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/690a1cdd0cf003368be1a76a_13-motor-grader.avif
  https://cdn.prod.website-files.com/6899a2f3f7995d5e3e31b7c6/690a1fa07ae075df24b55c3f_7-telehandler.avif

SECTION-BY-SECTION BREAKDOWN
1. Hero (first screen) <div> — "Your trusted partner in underground mining" — background: transparent, buttons: "OUR SERVICES", "TECHNOLOGY", contains video, contains imagery
2. <div> — "ABOUT US" — supporting text: "CoMinVi is a leading underground mining contractor with our Corporate Office and Central Workshop based in Guanajuato, Mexico." — background: #FFFFFF, flex column, buttons: "ABOUT US SEE MORE ABOUT US", contains imagery
3. <div> — "OUR SERVICES" — supporting text: "Leveraging our deep geological insight and engineering prowess, we partner with clients to transform raw opportunity into operational excellence." — background: #EBF0ED, flex column, contains imagery
4. <div> — "Minerals we extract" — background: #FFFFFF, flex row, contains imagery
5. <div> — "SAFETY POLICY" — supporting text: "At CoMinVi, we are convinced that all incidents and occupational illnesses are foreseeable, which is why we direct our efforts to make decisions and actions that reduce incidents of team members and o" — background: #FFFFFF, flex column, contains imagery
6. <div> — "TECHNOLOGY" — supporting text: "Our underground fleet features more than 360 specialized machines across key mining categories. Every unit is selected for durability, safety, and adaptability in confined, high-stakes environments." — background: #EBF0ED, flex column, contains imagery
7. <div> — "OUR TEAM" — supporting text: "“I enjoy working at this company because it has a strong presence and reputation both locally and nationally. I feel proud to represent it legally.”" — background: #FFFFFF, flex column, buttons: "JOB OFFERS SEE OUR JOB OFFERS", contains imagery
8. <div> — "OUR PARTNERS" — supporting text: "Leading mining companies trust CoMinVi to carry out their underground operations with safety, precision, and proven results." — background: #FFFFFF, flex column
9. <div> — background: #151515, flex column, contains imagery
10. <div> — supporting text: "2026 CoMinVi - Designed and developed by Holographik®" — background: #FFFFFF, flex column, buttons: "Our Services", "Technology", "Safety", contains imagery

SHAPE, DEPTH & SPACING
- Corner radii: 4px, 8px, 2px, 160px, 1000px
- Spacing scale (padding/gaps): 4px, 32px, 16px, 8px, 12.8px, 18.4px, 4.8px, 12px
- Structure: top navigation header, flexbox sections, grid sections

ANIMATION PATTERNS
- Named keyframe animations defined on the page: spin
