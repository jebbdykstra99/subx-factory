# Room rules

While an aria-modal dialog is open, the fixed legal bar has 0 tab stops.
While an aria-modal dialog is open, there are 0 tab stops outside the dialog, including after 200ms.
The legal bar stays 37px after the stamp.
Render tests load real stamped pages and never inject shell attributes.
A non-index page with a legal document or legal footer carries data-subx-shell="1", loads factory-shell.css, defaults to light, and does not keep a dead bottom:34px style.
