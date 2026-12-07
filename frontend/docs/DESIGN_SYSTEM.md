# FloodVision-AI design system

The frontend uses semantic CSS tokens in `src/styles/styles.css` for canvas, surfaces, text, actions, feedback, chart colors, focus, spacing, radius and motion. System fonts avoid additional downloads and font redistribution. Appearance follows system preference by default and can be overridden in account and public controls.

Public pages reserve dark navy for Earth observation and primary editorial sections. Workspace screens use the theme-aware canvas and elevated surfaces. Native forms, dialogs, tables and buttons preserve familiar keyboard behavior. Chart colors accompany labelled values. The extent diagram includes source bounds in text.

Primary interactive controls target 44 CSS pixels. The public and workspace shells use adaptive navigation at their existing breakpoints. Dashboard cards fit available width and use a six-column KPI row on wide screens. Local overflow belongs to tables rather than the page. Use the shared focus ring and honor reduced-motion preferences.

The landing evidence strip uses labelled, tabular numerals and keeps model benchmark measurements distinct from workspace data. The interactive Earth is loaded on demand and shares the hero background through a transparent WebGL canvas. Use the static illustration for fallback and retain visible imagery attribution when the textured globe is active.

The workflow uses ordered disclosure steps. Account details align labels and values in a shared grid. Analyses use sticky table headings and tabular KPI numerals.
