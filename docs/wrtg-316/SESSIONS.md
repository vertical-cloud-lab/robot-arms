**NOTE: THIS FILE MAY BE OUT OF DATE.**

# How a steering session goes

## Before you start

1. **Open the issue.** Create the next GitHub issue in order: `WRTG-Proposal-N`,
   `WRTG-Paper-N` or `WRTG-AI_Usage-N` (see the README's protocol).
2. **Name the session the same.** In Claude Code: `/rename WRTG-Proposal-N: <topic>`.
3. **Open the drafts in VS Code**, in the robot-arms window: open
   `docs/wrtg-316/Proposal/proposal.tex` and press Ctrl+Alt+V to show the PDF beside it. (The
   LaTeX settings are in both the repo's `.vscode/`, which git ignores locally, and
   `docs/wrtg-316/.vscode/`, so either window works. Use only one at a time.)

## During the session

- **Ask for a section.** "Draft the background section, three paragraphs, focus on X."
  Claude writes `sections/02-background.tex` and the PDF rebuilds within seconds.
- **React to what you see.** Read it in the preview and steer: "too much detail here,"
  "move this up," "call it Y everywhere." Claude edits and the PDF updates again.
- **Point at text.** Ctrl+click in the PDF jumps to that line of source, so you can name
  the exact paragraph you mean.
- **Leave notes in the source.** Write `% CLAUDE: <what to change>` comments in any
  `.tex` file and ask Claude to work through them.
- **Checkpoint.** Ask Claude to commit to the local history ("commit this") after a
  change you like. "Undo what you did to section 2" can then go back to it.

## Ending the session

1. **Commit** the drafts to the local history, with the session name in the message.
2. **Export** the transcript: `/export`.
3. **Check it** for passwords, API keys and anything from `Private/`; note what you removed.
4. **Post it** to the session's issue, with the commits that came out of it.

## Files

```
Proposal/
  proposal.tex          preamble + \input{} of each section
  refs.bib          sources (IEEE style); check every one yourself
  sections/
    01-intro.tex
    02-background.tex
```

Building by hand, if VS Code isn't open: `tectonic -X compile --synctex proposal.tex`
from inside `Proposal/`.
