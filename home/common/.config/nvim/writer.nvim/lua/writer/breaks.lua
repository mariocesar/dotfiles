-- Hard-wrapped paragraphs and double spaces: marked while reviewing, joined by :WriterUnwrap
local api = vim.api
local ts = vim.treesitter
local document = require('writer.document')

local M = {}

local marks = api.nvim_create_namespace('writer.breaks')
local paragraphs = ts.query.parse('markdown', '(paragraph (inline) @text)')

-- Calls back with each 0-based row of a paragraph, and whether a hard wrap ends it
local function each_row(buf, lines, callback)
  local root = ts.get_parser(buf, 'markdown'):parse()[1]:root()
  for _, node in paragraphs:iter_captures(root, buf) do
    local first, _, last, end_col = node:range()
    if end_col == 0 then last = last - 1 end
    for row = first, last do
      local line, following = lines[row + 1], lines[row + 2]
      -- two spaces or a backslash break on purpose, and so does a line of dialogue
      local wrapped = row < last
        and not (line:find('  $') or line:find('\\$') or following:find('^[%s>]*—%S'))
      callback(row, wrapped)
    end
  end
end

function M.show(buf)
  M.hide(buf)
  local lines = api.nvim_buf_get_lines(buf, 0, -1, false)
  local function mark(row, col, text)
    api.nvim_buf_set_extmark(buf, marks, row, col, {
      virt_text = { { text, 'WriterDim' } },
      virt_text_pos = 'overlay',
    })
  end
  each_row(buf, lines, function(row, wrapped)
    local line = lines[row + 1]
    if wrapped then mark(row, #line, '↵') end
    for start, stop in line:gmatch('[^%s>]()  +()%S') do
      mark(row, start - 1, ('·'):rep(stop - start))
    end
  end)
end

function M.hide(buf) api.nvim_buf_clear_namespace(buf, marks, 0, -1) end

--- Join the hard-wrapped lines among first..last into one line per paragraph.
function M.unwrap(first, last)
  local buf = api.nvim_get_current_buf()
  if not document.is_prose(buf) then
    return vim.notify('WriterUnwrap needs a document', vim.log.levels.WARN)
  end

  local lines = api.nvim_buf_get_lines(buf, 0, -1, false)
  local rows = {}
  each_row(buf, lines, function(row, wrapped)
    if wrapped and row + 1 >= first and row + 2 <= last then rows[#rows + 1] = row end
  end)
  -- from the end, so the rows above keep their numbers
  table.sort(rows, function(a, b) return a > b end)
  for _, row in ipairs(rows) do
    local stop = #lines[row + 1]:match('^(.-)%s*$')
    local start = #lines[row + 2]:match('^[%s>]*')
    api.nvim_buf_set_text(buf, row, stop, row + 1, start, { ' ' })
  end
  vim.notify(
    #rows == 0 and 'No hard wraps' or 'Joined ' .. #rows .. (#rows == 1 and ' line' or ' lines')
  )
end

return M
