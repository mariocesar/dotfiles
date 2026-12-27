# procfile.nvim

Syntax colors for Procfiles, the process lists that foreman, honcho and overmind
run.

The command half of each line is colored as shell. It applies to `Procfile`,
`Procfile.*` and `*.procfile`, and a `#` in the middle of a word, as in
`url#frag`, is not taken for a comment.

With [lazy.nvim](https://github.com/folke/lazy.nvim), from this folder:

```lua
{ dir = vim.fn.stdpath('config') .. '/procfile.nvim', ft = 'procfile' }
```
