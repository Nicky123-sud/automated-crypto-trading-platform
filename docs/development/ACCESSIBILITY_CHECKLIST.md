# Accessibility checklist for a person (S2-15f, #288)

The browser tests check rules, the keyboard and narrow screens. They cannot tell how a page sounds or feels. A person does this list once for each group of new pages and records the result in the pull request. It needs no trading and changes nothing.

Use your own running AfrikaFX, signed in, and visit **Sign in, Overview, Orders, Markets and Strategies**.

| # | Do this | It passes when |
|---|---|---|
| 1 | Windows: start NVDA, open AfrikaFX in Firefox, and press Tab, then H, through each page | You hear the page name, each heading, and each link or button by a name that makes sense |
| 2 | Same, on Overview | You hear the environment, whether anything is halted, and "unavailable" where a value is missing |
| 3 | iPhone: turn on VoiceOver, open AfrikaFX in Safari, open the menu, choose Orders, and swipe through a row | The menu opens, reads its links and closes; a row reads its values with their names |
| 4 | Computer: zoom the browser to 200%, then 400% | Nothing is cut off or overlaps, and only wide tables scroll sideways |
| 5 | Windows: Settings, Accessibility, Contrast themes: turn one on | Text, borders, the focus ring and status words are all visible |

VoiceOver on an iPhone needs AfrikaFX at an HTTPS address, which a local start does not have. Until then record step 3 as "not done: no HTTPS".

Record it like this:

| Date | Version (commit) | Step | Result | What went wrong |
|---|---|---|---|---|
