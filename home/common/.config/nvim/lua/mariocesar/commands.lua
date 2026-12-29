local cmd = vim.api.nvim_create_user_command

cmd("Cwd", "cd %:p:h", { desc = "Set cwd to the directory of the current file" })
cmd("Run", '!"%:p"', { desc = "Execute the current file" })
-- Not $MYVIMRC, which only requires this one; `gf` on a require opens that file
cmd("Config", "edit " .. vim.fn.stdpath("config") .. "/lua/mariocesar/init.lua", { desc = "Edit init.lua" })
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
