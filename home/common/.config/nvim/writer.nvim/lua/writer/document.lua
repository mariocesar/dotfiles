-- Headings and word counts of a markdown buffer, counting only what a reader reads
local ts = vim.treesitter

local M = {}

local prose = ts.query.parse('markdown', '[(inline) (pipe_table_cell)] @prose')
-- a heading inside a quote or a list opens no section
local headings = ts.query.parse(
  'markdown',
  '([(atx_heading) (setext_heading)] @heading (#not-has-ancestor? @heading block_quote list_item))'
)

-- ASCII letters and digits, or the first byte of a letter beyond ASCII: not ¿ « — → or emoji
local LETTER = '[%w\195-\225\227-\239]'

function M.is_prose(buf) return vim.list_contains({ 'markdown', 'text', '' }, vim.bo[buf].filetype) end

local last = {}

--- Each heading has { level, row, text, words }; its words include the subheadings under it.
function M.read(buf)
  local tick = vim.api.nvim_buf_get_changedtick(buf)
  if last.buf == buf and last.tick == tick then return last end

  local root = ts.get_parser(buf, 'markdown'):parse()[1]:root()
  local lines = vim.api.nvim_buf_line_count(buf)

  local words = {}
  for _, node in prose:iter_captures(root, buf) do
    local row = node:start()
    local text = ts.get_node_text(node, buf):gsub('%]%b()', ']')
    for line in vim.gsplit(text, '\n', { plain = true }) do
      for word in line:gmatch('%S+') do
        if word:find(LETTER) then words[row] = (words[row] or 0) + 1 end
      end
      row = row + 1
    end
  end

  local before = { [0] = 0 } -- before[n]: words in the first n lines
  for row = 0, lines do
    before[row + 1] = before[row] + (words[row] or 0)
  end

  local list = {}
  for _, node in headings:iter_captures(root, buf) do
    local first, final = node:child(0), node:child(node:child_count() - 1)
    local level = first:type():match('^atx_h(%d)') or final:type():match('^setext_h(%d)')
    local title = node:field('heading_content')[1]
    local text = title and vim.trim(ts.get_node_text(title, buf)) or ''
    list[#list + 1] = {
      level = tonumber(level),
      row = node:start(),
      text = text:gsub('!?%[(.-)%]%b()', '%1'):gsub('[*`]', ''):gsub('%s+', ' '),
    }
  end

  for i, heading in ipairs(list) do
    local stop = lines
    for j = i + 1, #list do
      if list[j].level <= heading.level then
        stop = list[j].row
        break
      end
    end
    heading.words = before[stop] - before[heading.row]
  end

  last = { buf = buf, tick = tick, words = before[lines], headings = list }
  return last
end

--- Index of the heading whose section holds the 0-based row, nil above the first one.
function M.heading_at(doc, row)
  local found
  for i, heading in ipairs(doc.headings) do
    if heading.row > row then break end
    found = i
  end
  return found
end

--- 10000 -> 10.000
function M.format(number)
  return (tostring(number):reverse():gsub('(%d%d%d)', '%1.'):reverse():gsub('^%.', ''))
end

return M
