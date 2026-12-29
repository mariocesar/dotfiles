# writer.nvim

A writing mode for Markdown: insert mode is for drafting, normal mode is for
reviewing.

While drafting, everything but the current paragraph is dimmed and nothing is
marked as wrong. Back in normal mode the spelling marks return, with the word
counts of the section and the document. Only prose counts, not code or link
targets. The mode doesn't save the document: a dim `unsaved` beside the counts
tells when it has changes that aren't on disk.

| Command              | What it does                                                        |
| -------------------- | ------------------------------------------------------------------- |
| `:WriterMode`        | Turns the mode on or off                                            |
| `:WriterToc`         | Sidebar with the headings and their word counts; `<CR>` goes to one |
| `:WriterSpell es en` | Languages to check in this document                                 |
| `:WriterUnwrap`      | Turns hard-wrapped paragraphs into one line each                    |
| `:Proofread`         | Grammar suggestions in the quickfix list, from a local LanguageTool |

In the mode, `z=` opens a small popup with the suggestions, `j` and `k` move by
screen line, and `<<`, `>>`, `--` and `...` become `«`, `»`, `—` and `…`. The
arrow keys are off outside insert mode, to build the `hjkl` habit.

## Install

It needs [no-neck-pain.nvim](https://github.com/shortcuts/no-neck-pain.nvim) for
the margins, and `languagetool` on `$PATH` for `:Proofread`. With
[lazy.nvim](https://github.com/folke/lazy.nvim), from this folder:

```lua
{
  dir = vim.fn.stdpath('config') .. '/writer.nvim',
  cmd = { 'WriterMode', 'WriterToc', 'WriterSpell', 'WriterUnwrap', 'Proofread' },
  dependencies = { 'shortcuts/no-neck-pain.nvim' },
  opts = {},
}
```

The defaults:

```lua
opts = {
  width = 80,
  zoom = 1.5, -- Neovide only, a terminal keeps its font size
  languages = { 'es', 'en' },
  wordlist = nil, -- where zg saves words, ends in .utf-8.add
  glyphs = { ['<<'] = '«', ['>>'] = '»', ['--'] = '—', ['...'] = '…' },
}
```
