local global = vim.g
local map = vim.keymap.set

-- Matched to Ghostty by screenshot: padding is in physical px, so 24 is its 12pt at 2x.
global.neovide_padding_top = 24
global.neovide_padding_bottom = 24
global.neovide_padding_left = 24
global.neovide_padding_right = 24
vim.opt.linespace = 1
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
  local project = require("mariocesar.au")("user_project")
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
