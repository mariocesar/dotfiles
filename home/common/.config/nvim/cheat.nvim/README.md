# cheat.nvim

Opens your own cheat sheet in a popup.

`:Cheat` shows the first `cheatsheet.md` in the runtimepath, so one next to your
`init.lua` is enough. `q` or `<Esc>` closes it. [Mine](../cheatsheet.md) is an
example.

With [lazy.nvim](https://github.com/folke/lazy.nvim), from this folder:

```lua
{ dir = vim.fn.stdpath('config') .. '/cheat.nvim', cmd = 'Cheat' }
```
