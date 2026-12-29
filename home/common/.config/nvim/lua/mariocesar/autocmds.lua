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
    vim.treesitter.stop(args.buf) -- first: stopping it turns syntax back on
    vim.bo[args.buf].syntax = "off"
  end
end
