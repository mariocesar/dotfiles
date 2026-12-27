-- Typographic marks typed with plain keys: << becomes «
local api = vim.api

local M = {}

local group = api.nvim_create_augroup('writer.glyphs', {})

-- Places where the keys mean themselves
local LITERAL = {
  fenced_code_block = true,
  html_block = true,
  indented_code_block = true,
  minus_metadata = true,
  plus_metadata = true,
}

local function is_literal(before, char)
  if char == '>' and before:find('^[%s>]*$') then return true end -- a nested quote
  if select(2, before:gsub('`', '')) % 2 == 1 then return true end -- a code span
  if before:find('<![^>]*$') or before:find('%]%([^)]*$') then return true end -- a comment, a link target

  vim.treesitter.get_parser(0, 'markdown'):parse()
  local row = api.nvim_win_get_cursor(0)[1] - 1
  local node =
    vim.treesitter.get_node({ pos = { row, math.max(#before - 1, 0) }, ignore_injections = true })
  while node do
    if LITERAL[node:type()] then return true end
    node = node:parent()
  end
  return false
end

function M.attach(buf, glyphs)
  local function expand(char)
    local before = api.nvim_get_current_line():sub(1, api.nvim_win_get_cursor(0)[2])
    for keys, glyph in pairs(glyphs) do
      if keys:sub(-1) == char then
        local typed
        if vim.endswith(before, glyph) then
          -- once more goes back to the keys, so --- still makes a rule or a table
          typed = '\b' .. keys .. char
        elseif vim.endswith(before, keys:sub(1, -2)) then
          typed = ('\b'):rep(#keys - 1) .. glyph
        end
        if typed and not is_literal(before, char) then
          return (typed:gsub('<', '<lt>'):gsub('\b', '<BS>'))
        end
      end
    end
    return char == '<' and '<lt>' or char
  end

  for keys in pairs(glyphs) do
    local char = keys:sub(-1)
    vim.keymap.set(
      'i',
      char,
      function() return expand(char) end,
      { buffer = buf, expr = true, desc = 'Type a glyph' }
    )
  end
  -- Listening is enough: nvim then inserts a macro's keys one by one, not after all are mapped
  api.nvim_create_autocmd(
    'InsertCharPre',
    { group = group, buffer = buf, callback = function() end }
  )
end

function M.detach(buf, glyphs)
  api.nvim_clear_autocmds({ group = group, buffer = buf })
  for keys in pairs(glyphs) do
    pcall(vim.keymap.del, 'i', keys:sub(-1), { buffer = buf })
  end
end

return M
