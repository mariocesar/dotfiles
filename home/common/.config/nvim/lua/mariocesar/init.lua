vim.g.mapleader = ","
vim.g.maplocalleader = "\\"

vim.g.loaded_python3_provider = 0
vim.g.loaded_ruby_provider = 0
vim.g.loaded_perl_provider = 0
vim.g.loaded_node_provider = 0
vim.g.loaded_nvim_dir_plugin = 1

-- nvim-tree replaces netrw, which would otherwise race it for directory buffers
vim.g.loaded_netrw = 1
vim.g.loaded_netrwPlugin = 1

-- theme, treesitter and lsp load from their entries in plugins.lua
require("mariocesar.lazy")
require("mariocesar.options")
require("mariocesar.commands")
require("mariocesar.keymaps")
require("mariocesar.autocmds")

if vim.g.neovide then
  require("mariocesar.neovide") -- after keymaps: it replaces <leader>q
end

-- TODO: load init.lua from a working directory. Similar to .envrc load setup
