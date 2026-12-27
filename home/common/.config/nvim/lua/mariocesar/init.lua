local opt = vim.opt
local global = vim.g

global.mapleader = ","
global.maplocalleader = "\\"

global.loaded_python3_provider = 0
global.loaded_ruby_provider = 0
global.loaded_perl_provider = 0
global.loaded_node_provider = 0
global.loaded_nvim_dir_plugin = 1

-- nvim-tree replaces netrw, which would otherwise race it for directory buffers
global.loaded_netrw = 1
global.loaded_netrwPlugin = 1

require("mariocesar.lazy")

-- Options

opt.mouse = "a"
opt.cursorline = true
opt.scrolloff = 10
opt.splitbelow = true
opt.splitright = true

opt.ignorecase = true
opt.smartcase = true
opt.inccommand = "split"
opt.grepprg = "rg --vimgrep"

opt.tabstop = 2
opt.shiftwidth = 2
opt.softtabstop = 2
opt.expandtab = true
opt.smartindent = true
opt.breakindent = true
opt.autowrite = true

opt.modelines = 10
opt.swapfile = false
opt.writebackup = false
opt.undofile = true

opt.updatetime = 250
opt.timeoutlen = 300

opt.wildignore = {
  "*/.git/**",
  "*/.idea/**",
  "*/.cache/**",
  "*/*_cache/*",
  "*/__pycache__/",
  "*/node_modules/**",
  "*/venv/**",
  "*/.venv/**",
  "*/tmp/**",
  "*/var/**",
  "*.o",
  "*.so",
  "*.pyc",
  "*.swp",
  "*~",
  "*.zip",
  "*.tar.gz",
  "*.min.*",
  "*.png",
  "*.jpg",
  "*.jpeg",
  "*.gif",
  "*.svg",
  "*DS_Store*",
}

if not global.vscode then
  opt.number = true
  opt.signcolumn = "yes"
  opt.list = true
  opt.listchars = { tab = "▸ ", trail = "·", extends = ">", precedes = "<", nbsp = "␣" }

  -- The default bar already shows problem counts and the ruler; add the branch and LSP progress
  local statusline = vim.api.nvim_get_option_info2("statusline", {}).default
  opt.statusline = (statusline:gsub("%%=", "%%( %%{get(b:, 'gitsigns_head', '')}%%)%%=%%( %%{v:lua.vim.lsp.status()}%%)", 1))

  -- Window title in the form: "file - project"
  opt.title = true
  opt.titlestring = "%{expand('%:t') != '' ? expand('%:t') .. ' - ' : ''}%{fnamemodify(getcwd(), ':t')}"

  require("tokyonight").setup({
    styles = { sidebars = "transparent" },
    -- vim-clap only derives its own colors for groups that don't exist yet
    on_highlights = function(hl, c)
      hl.ClapInput = { bg = c.bg_highlight }
      hl.ClapSearchText = { fg = c.fg, bg = c.bg_highlight, bold = true }
      hl.ClapSpinner = { fg = c.blue, bg = c.bg_highlight, bold = true }
      hl.ClapIndicator = { fg = c.comment, bg = c.bg_highlight }
      hl.ClapDisplay = { fg = c.fg_dark, bg = c.bg_dark }
      hl.ClapPreview = { bg = c.bg_dark }
      hl.ClapCurrentSelection = { fg = c.fg, bg = c.bg_highlight, bold = true }
      hl.ClapCurrentSelectionSign = { fg = c.blue, bg = c.bg_highlight }
      hl.ClapSelected = { fg = c.magenta, bold = true }
      hl.ClapSelectedSign = { fg = c.magenta }
    end,
  })
  vim.cmd.colorscheme("tokyonight-night")
end

-- Clipboard

-- No display over ssh, and nvim's own OSC 52 fallback is skipped once 'clipboard' is set
if vim.env.SSH_TTY then
  local osc52 = require("vim.ui.clipboard.osc52")
  -- Paste from nvim's own register: OSC 52 reads make Ghostty prompt on every `p`
  local function paste()
    return { vim.fn.split(vim.fn.getreg(""), "\n"), vim.fn.getregtype("") }
  end
  global.clipboard = {
    name = "OSC 52",
    copy = { ["+"] = osc52.copy("+"), ["*"] = osc52.copy("*") },
    paste = { ["+"] = paste, ["*"] = paste },
  }
end

-- Resolving the clipboard provider runs external tools; keep it off the startup path
vim.schedule(function()
  opt.clipboard = "unnamedplus"
end)

-- Filetype

vim.filetype.add({ extension = { jinja = "jinja", jinja2 = "jinja", j2 = "jinja" } })

-- Commands

local cmd = vim.api.nvim_create_user_command

cmd("Cwd", "cd %:p:h", { desc = "Set cwd to the directory of the current file" })
cmd("Run", '!"%:p"', { desc = "Execute the current file" })
-- This file, not $MYVIMRC: that one only requires it, and require caches it after the first run
local config = vim.fn.stdpath("config") .. "/lua/mariocesar/init.lua"
cmd("Config", "edit " .. config, { desc = "Edit init.lua" })
cmd("Reload", function()
  vim.cmd.source(config)
  vim.notify("Reloaded " .. vim.fn.fnamemodify(config, ":~"))
end, { desc = "Source init.lua" })
cmd("Cheat", function()
  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, vim.fn.readfile(vim.fn.stdpath("config") .. "/cheatsheet.md"))
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].modifiable = false

  local width = math.min(108, vim.o.columns - 4)
  local height = math.floor(vim.o.lines * 0.8)
  local win = vim.api.nvim_open_win(buf, true, {
    relative = "editor",
    width = width,
    height = height,
    row = math.floor((vim.o.lines - height) / 2) - 1,
    col = math.floor((vim.o.columns - width) / 2),
    style = "minimal",
    border = "rounded",
  })
  vim.bo[buf].filetype = "markdown"
  for _, key in ipairs({ "q", "<Esc>" }) do
    vim.keymap.set("n", key, function() vim.api.nvim_win_close(win, true) end, { buffer = buf, nowait = true })
  end
end, { desc = "Show the keybinding cheat sheet in a popup" })
cmd("Grep", "silent grep! <args>", { nargs = "+", desc = "Grep into quickfix without jumping to the first match" })

cmd("CopyRef", function(o)
  -- Copies in normal mode buffer path and line number, in visual mode does the line range, example:
  -- nvim/init.lua:54
  -- nvim/init.lua:10-12

  local ref = vim.fn.expand("%:.") .. ":" .. o.line1
  if o.line2 ~= o.line1 then
    ref = ref .. "-" .. o.line2
  end
  vim.fn.setreg("+", ref)
  vim.notify("Copied " .. ref)
end, { range = true, desc = "Copy path:line, or path:start-end for a selection" })

cmd("Changed", function()
  require("gitsigns").setqflist("all")
end, { desc = "Quickfix list of every changed hunk in the repo" })

-- Keymaps

-- vim.keymap.set with silent as the default
local function map(mode, lhs, rhs, o)
  vim.keymap.set(mode, lhs, rhs, vim.tbl_extend("keep", o or {}, { silent = true }))
end

map("n", "<leader>s", "<cmd>write<cr>", { desc = "Save buffer" })
map("n", "<leader>q", "<cmd>quit<cr>", { desc = "Quit" })
map("n", "<leader>%", "<cmd>vsplit<cr>", { desc = "Split vertical" })
map("n", '<leader>"', "<cmd>split<cr>", { desc = "Split horizontal" })
map("n", "<leader>c", "<cmd>tabnew<cr>", { desc = "New tab" })
map("n", "<leader>n", "<cmd>tabnext<cr>", { desc = "Switch to next tab" })
map("n", "<leader>f", vim.lsp.buf.format, { desc = "Format the current buffer" })
map("n", "<leader>S", [[:%s/\<<C-r><C-w>\>/<C-r><C-w>/gI<Left><Left><Left>]], { desc = "Quickly select, search and replace" })
map("n", "<C-j>", "<C-d>zz", { desc = "Scroll down and center" })
map("n", "<C-k>", "<C-u>zz", { desc = "Scroll up and center" })
map("n", "<esc><esc>", "<cmd>nohlsearch<cr><C-l>", { desc = "Cleanup search highlight and redraw" })
map("n", "J", "mzJ`z", { desc = "Join lines without moving the cursor" })
map("n", "n", "nzzzv", { desc = "Jumps to the next match and center" })
map("n", "N", "Nzzzv", { desc = "Jumps to the previous match and center" })
map("n", "<C-]>", "<cmd>cnext<CR>zz", { desc = "Focus on the next quickfix item" })
map("n", "<C-[>", "<cmd>cprev<CR>zz", { desc = "Focus on the previous quickfix item" })

map("n", "<leader>l", function()
  if vim.fn.getqflist({ winid = 0 }).winid ~= 0 then
    vim.cmd.cclose()
  else
    vim.cmd.copen()
  end
end, { desc = "Toggle the quickfix list" })

map("n", "<leader>e", "<cmd>NvimTreeToggle<cr>", { desc = "Toggle the file tree sidebar" })
map("n", "<leader>ww", "<cmd>WriterMode<cr>", { desc = "Toggle the writing mode" })
map("n", "<leader>ve", "<cmd>Config<cr>", { desc = "Edit init.lua" })
map("n", "<leader>vr", "<cmd>Reload<cr>", { desc = "Source init.lua" })

-- :terminal takes the rest of the line as its command, so `| startinsert` can't chain
map("n", "<leader>t", function()
  vim.cmd("below terminal")
  vim.cmd.startinsert()
end, { desc = "Open a terminal below" })

map("n", "<leader><leader>", "<cmd>Clap buffers<cr>", { desc = "Switch to an open buffer" })
map("n", "<leader>p", "<cmd>Clap files<cr>", { desc = "Navigate files in the current working directory" })
map("n", "<leader>d", "<cmd>Clap dotfiles<cr>", { desc = "Open some dotfile" })
map("n", "<leader>b", "<cmd>Clap blines<cr>", { desc = "Search lines in the current buffer" })
map("n", "<leader>g", "<cmd>Clap grep<cr>", { desc = "Live grep in the project" })
map("n", "<leader>G", "<cmd>Clap grep ++query=<cword><cr>", { desc = "Live grep the word under cursor" })
-- `:` not <cmd>: leaving visual mode first sets the '< '> marks @visual reads
map("v", "<leader>g", ":<C-u>Clap grep ++query=@visual<cr>", { desc = "Live grep the selection" })

map("v", "<", "<gv", { desc = "Keep the selection when indenting" })
map("v", ">", ">gv", { desc = "Keep the selection when indenting" })
map("v", "K", ":m '<-2<CR>gv=gv", { desc = "Move selected line up" })
map("v", "J", ":m '>+1<CR>gv=gv", { desc = "Move selected line down" })

map("t", "<esc><esc>", "<C-\\><C-n>", { desc = "Exit terminal mode" })

map("v", "<C-c>", function()
  vim.api.nvim_command("normal! gvy")
  vim.notify("Copied to clipboard")
end, { desc = "Copy to clipboard" })
map("n", "<D-v>", "a<C-r>+<Esc>", { desc = "Paste" })
map("i", "<D-v>", "<C-r>+", { desc = "Paste" })
map("c", "<D-v>", "<C-r>+", { desc = "Paste" })

-- Autocommands

local au = require("mariocesar.au")

-- briefly highlight a selection on yank
local yank = au("user_yank")

function yank.TextYankPost()
  vim.hl.on_yank()
end

-- open the quickfix list after :grep
local grep = au("user_grep")
local results = grep("QuickFixCmdPost", { pattern = "grep" })

function results.handler()
  vim.cmd.cwindow()
end

-- progress messages only reach the statusline on a redraw
local progress = au("user_lsp_progress")

function progress.LspProgress()
  vim.cmd.redrawstatus()
end

-- skip syntax highlighting for large files
local bigfile = au("user_bigfile")

function bigfile.BufReadPost(args)
  if vim.fn.getfsize(args.file) > 100 * 1024 then
    vim.bo[args.buf].syntax = "off"
  end
end

-- Neovide

if global.neovide then
  -- Matched to Ghostty by screenshot: padding is in physical px, so 24 is its 12pt at 2x.
  global.neovide_padding_top = 24
  global.neovide_padding_bottom = 24
  global.neovide_padding_left = 24
  global.neovide_padding_right = 24
  opt.linespace = 1
  global.neovide_text_contrast = 0.9 -- stands in for font-thicken
  global.neovide_opacity = 1.0
  global.neovide_normal_opacity = 0.95

  -- Ghostty's zoom and paste chords; Neovide has neither.
  global.neovide_scale_factor = 1.0
  local function zoom(by)
    global.neovide_scale_factor = by and global.neovide_scale_factor * by or 1.0
  end

  map("n", "<C-=>", function()
    zoom(1.1)
  end, { desc = "Zoom in" })

  map("n", "<C-->", function()
    zoom(1 / 1.1)
  end, { desc = "Zoom out" })

  map("n", "<C-0>", function()
    zoom()
  end, { desc = "Reset zoom" })

  map({ "n", "i", "c", "t" }, "<C-S-v>", function()
    vim.api.nvim_paste(vim.fn.getreg("+"), true, -1)
  end, { desc = "Paste" })

  -- Instead of :q, close the buffer keep the window open.
  map("n", "<leader>q", "<cmd>bdelete<cr>", { desc = "Close buffer" })

  -- Start like `code .`: tree on the left, an empty editor focused beside it
  -- Absolute now: no argument resolves to the cwd, and nvim-tree has moved into a relative one by VimEnter
  local start = vim.fn.fnamemodify(vim.fn.argv(0), ":p")
  if vim.fn.isdirectory(start) == 1 then
    local project = au("user_project")
    function project.VimEnter()
      -- nvim-tree only changes the window's directory; make the project global
      vim.cmd.cd(start)
      local tree = require("nvim-tree.api").tree
      -- a directory argument has nvim-tree fill the window; close it so it reopens as the sidebar
      tree.close()
      tree.toggle({ focus = false })
    end
  end

  global.neovide_hide_mouse_when_typing = true
  global.neovide_remember_window_size = true
  global.neovide_fullscreen = false
  global.neovide_confirm_quit = true
  global.neovide_scroll_animation_length = 0.1
  global.neovide_cursor_animation_length = 0.05
  global.neovide_cursor_trail_size = 0.25
  global.neovide_cursor_animate_in_insert_mode = false -- typed text lands before the gliding cursor does
  global.neovide_refresh_rate = 60
end

-- TODO: load init.lua from a working directory. Similar to .envrc load setup
