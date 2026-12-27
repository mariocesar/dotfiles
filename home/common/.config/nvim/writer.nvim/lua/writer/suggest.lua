-- Small popup under a word with its spelling suggestions, or the fixes :Proofread found there
local api = vim.api
local proofread = require('writer.proofread')

local M = {}

-- Arrows move because it's an ordinary buffer
local function popup(row, col, options, title, accept)
  local source = api.nvim_get_current_win()
  local lines, width = {}, title and math.min(vim.fn.strdisplaywidth(title), 60) + 2 or 0
  for i, option in ipairs(options) do
    lines[i] = ' ' .. option .. ' '
    width = math.max(width, vim.fn.strdisplaywidth(lines[i]))
  end

  local buf = api.nvim_create_buf(false, true)
  api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].bufhidden = 'wipe'
  vim.bo[buf].modifiable = false

  local above = vim.fn.screenpos(source, row + 1, col + 1).row + #lines + 3 > vim.o.lines
  local win = api.nvim_open_win(buf, true, {
    relative = 'win',
    win = source,
    bufpos = { row, col },
    anchor = above and 'SW' or 'NW',
    row = above and 0 or 1,
    col = -2, -- the border and the space, so the options line up with the word
    width = width,
    height = #lines,
    style = 'minimal',
    border = 'rounded',
    title = title and { { ' ' .. title .. ' ', 'WriterDim' } },
  })
  vim.wo[win].cursorline = true
  vim.wo[win].winhighlight = 'NormalFloat:Normal,FloatBorder:WriterDim'

  local function close()
    if api.nvim_win_is_valid(win) then api.nvim_win_close(win, true) end
  end
  local function take()
    local option = options[vim.fn.line('.')]
    close()
    api.nvim_set_current_win(source)
    accept(option)
  end
  for lhs, rhs in pairs({ ['<CR>'] = take, ['<2-LeftMouse>'] = take, ['<Esc>'] = close, q = close }) do
    vim.keymap.set('n', lhs, rhs, { buffer = buf, nowait = true })
  end
  api.nvim_create_autocmd('WinLeave', { buffer = buf, once = true, callback = close })
end

function M.open()
  require('writer').colors()
  local buf = api.nvim_get_current_buf()
  local row, col = unpack(api.nvim_win_get_cursor(0))
  row = row - 1

  local match = proofread.at(buf, row, col)
  if match then
    if #match.fixes == 0 then return vim.notify(match.message) end
    return popup(match.row, match.col, match.fixes, match.message, function(fix)
      api.nvim_buf_set_text(buf, match.row, match.col, match.end_row, match.end_col, { fix })
      proofread.fixed(buf, match.id)
    end)
  end

  -- The misspelling under the cursor, else the word there: a right word may still miss its accent
  local word = vim.fn.spellbadword()[1]
  local start = api.nvim_win_get_cursor(0)[2]
  if word == '' or start > col then
    word, start =
      unpack(vim.fn.matchstrpos(api.nvim_get_current_line(), ('\\k*\\%%%dc\\k\\+'):format(col + 1)))
  end
  api.nvim_win_set_cursor(0, { row + 1, col })
  local options = word ~= '' and vim.fn.spellsuggest(word, 6) or {}
  if #options == 0 then return vim.notify('No suggestions here') end
  popup(row, start, options, nil, function(option)
    api.nvim_buf_set_text(buf, row, start, row, start + #word, { option })
    api.nvim_win_set_cursor(0, { row + 1, start })
  end)
end

return M
