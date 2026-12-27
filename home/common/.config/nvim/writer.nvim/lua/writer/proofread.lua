-- Grammar of the prose, checked by a local LanguageTool into the quickfix list
local api = vim.api
local ts = vim.treesitter

local M = {}

-- Extmarks keep a match on its text while the document changes
local marks = api.nvim_create_namespace('writer.proofread')
local matches = {} -- buffer -> extmark id -> { fixes, message }
local list -- id of the quickfix list

local prose = ts.query.parse('markdown', '[(inline) (pipe_table_cell)] @prose')

-- What LanguageTool must not see: it would read the markup as punctuation
local markup = {
  markdown = ts.query.parse('markdown', '(block_continuation) @markup'),
  markdown_inline = ts.query.parse(
    'markdown_inline',
    [[
      [(emphasis_delimiter) (code_span_delimiter) (link_destination) (link_title) (link_label) (html_tag)] @markup
      (inline_link ["[" "]" "(" ")"] @markup)
      (full_reference_link ["[" "]"] @markup)
      (collapsed_reference_link ["[" "]"] @markup)
      (shortcut_link ["[" "]"] @markup)
      (image ["!" "[" "]" "(" ")"] @markup)
      (code_span) @code
    ]]
  ),
}

--- Check the lines first..last of the current buffer.
function M.run(first, last)
  if vim.fn.executable('languagetool') == 0 then
    return vim.notify('Proofread needs languagetool installed', vim.log.levels.ERROR)
  end

  local buf = vim.api.nvim_get_current_buf()
  local lines = vim.api.nvim_buf_get_lines(buf, 0, -1, false)
  local parser = ts.get_parser(buf, 'markdown')
  parser:parse(true)

  local skips, code = {}, {} -- row -> list of { start column, end column }
  parser:for_each_tree(function(tree, ltree)
    local query = markup[ltree:lang()]
    if not query then return end
    for id, node in query:iter_captures(tree:root(), buf) do
      local ranges = query.captures[id] == 'code' and code or skips
      local row, col, end_row, end_col = node:range()
      for r = row, end_row do
        ranges[r] = ranges[r] or {}
        table.insert(
          ranges[r],
          { r == row and col or 0, r == end_row and end_col or #(lines[r + 1] or '') }
        )
      end
    end
  end)

  -- The text to check, and where each piece of it sits in the buffer. LanguageTool counts in UTF-16.
  local text, pieces, offset = {}, {}, 0
  local function add(str)
    text[#text + 1] = str
    offset = offset + vim.str_utfindex(str, 'utf-16')
  end
  for _, node in prose:iter_captures(parser:trees()[1]:root(), buf) do
    local row, col, end_row, end_col = node:range()
    if row + 1 <= last and end_row + 1 >= first then
      for r = row, end_row do
        local line = lines[r + 1] or ''
        local at = r == row and col or 0
        local stop = r == end_row and end_col or #line
        local cuts = skips[r] or {}
        table.sort(cuts, function(a, b) return a[1] < b[1] end)
        for _, cut in ipairs(vim.list_extend(vim.list_slice(cuts), { { stop, stop } })) do
          if cut[1] >= at and cut[1] <= stop then
            if cut[1] > at then
              pieces[#pieces + 1] =
                { offset = offset, row = r, col = at, text = line:sub(at + 1, cut[1]) }
              add(pieces[#pieces].text)
            end
            at = cut[2]
          end
        end
        add('\n')
      end
      add('\n')
    end
  end
  if #pieces == 0 then return vim.notify('Nothing to proofread') end

  local function locate(position)
    local found = pieces[1]
    for _, piece in ipairs(pieces) do
      if piece.offset > position then break end
      found = piece
    end
    local units = math.min(position - found.offset, vim.str_utfindex(found.text, 'utf-16'))
    return found.row + 1, found.col + vim.str_byteindex(found.text, 'utf-16', units) + 1
  end

  require('writer').spelling(buf)
  local language = ({ es = { '-l', 'es' }, en = { '-l', 'en-US' } })[vim.bo[buf].spelllang]
  local command = { 'languagetool', '--json', '--clean-overlapping', '-c', 'utf-8' }
  vim.list_extend(command, language or { '--autoDetect' })
  -- Spelling is the editor's, which knows the personal words. List items start in lowercase.
  vim.list_extend(
    command,
    { '-d', 'MORFOLOGIK_RULE_ES,MORFOLOGIK_RULE_EN_US,UPPERCASE_SENTENCE_START', '-' }
  )

  vim.notify('Proofreading…')
  vim.system(
    command,
    { stdin = table.concat(text), text = true },
    vim.schedule_wrap(function(result)
      -- --autoDetect prints the language it chose before the JSON
      local ok, report = pcall(vim.json.decode, (result.stdout or ''):match('{.*'))
      if result.code ~= 0 or not ok then
        return vim.notify(
          'languagetool failed: ' .. vim.trim(result.stderr or ''),
          vim.log.levels.ERROR
        )
      end

      api.nvim_buf_clear_namespace(buf, marks, 0, -1)
      matches[buf] = {}
      local items = {}
      for _, match in ipairs(report.matches) do
        local lnum, col = locate(match.offset)
        local end_lnum, end_col = locate(match.offset + match.length)
        local in_code = vim
          .iter(code[lnum - 1] or {})
          :any(function(span) return col <= span[2] and end_col - 1 > span[1] end)
        local fixes = {}
        for i = 1, math.min(8, #match.replacements) do
          fixes[i] = match.replacements[i].value
        end
        if not in_code then
          local id = api.nvim_buf_set_extmark(
            buf,
            marks,
            lnum - 1,
            col - 1,
            { end_row = end_lnum - 1, end_col = end_col - 1, strict = false }
          )
          matches[buf][id] = { fixes = fixes, message = match.message }
          items[#items + 1] = {
            bufnr = buf,
            lnum = lnum,
            col = col,
            end_lnum = end_lnum,
            end_col = end_col,
            text = (
              #fixes > 0 and table.concat(fixes, ', ', 1, math.min(3, #fixes)) .. ' · ' or ''
            ) .. match.message,
            user_data = id,
          }
        end
      end
      vim.fn.setqflist({}, ' ', { title = 'Proofread', items = items })
      list = vim.fn.getqflist({ id = 0 }).id
      vim.cmd.cwindow()
      vim.notify(
        #items == 0 and 'Nothing to correct'
          or #items .. (#items == 1 and ' suggestion' or ' suggestions')
      )
    end)
  )
end

--- The match under the 0-based position, nil when there is none.
function M.at(buf, row, col)
  local at = { row, col }
  for _, mark in
    ipairs(api.nvim_buf_get_extmarks(buf, marks, at, at, { details = true, overlap = true }))
  do
    local id, start_row, start_col, details = unpack(mark)
    local match = (matches[buf] or {})[id]
    if match and (details.end_row > row or details.end_col > col) then
      return {
        id = id,
        row = start_row,
        col = start_col,
        end_row = details.end_row,
        end_col = details.end_col,
        fixes = match.fixes,
        message = match.message,
      }
    end
  end
end

--- Tick a match off the quickfix list, and move the others to where their text is now.
function M.fixed(buf, id)
  matches[buf][id] = nil
  local quickfix = vim.fn.getqflist({ id = list, items = 0, idx = 0 })
  for _, item in ipairs(quickfix.items) do
    if item.user_data == id then
      item.text = '✓ ' .. item.text
    elseif matches[item.bufnr] and matches[item.bufnr][item.user_data] then
      local mark = api.nvim_buf_get_extmark_by_id(buf, marks, item.user_data, { details = true })
      item.lnum, item.col = mark[1] + 1, mark[2] + 1
      item.end_lnum, item.end_col = mark[3].end_row + 1, mark[3].end_col + 1
    end
  end
  vim.fn.setqflist({}, 'r', { id = list, items = quickfix.items, idx = quickfix.idx })
end

return M
