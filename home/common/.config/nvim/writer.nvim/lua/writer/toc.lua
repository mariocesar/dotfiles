-- Sidebar with the headings of the current document, following the cursor and the edits
local api = vim.api
local document = require('writer.document')

local M = {}

local WIDTH = 30

local group = api.nvim_create_augroup('writer.toc', {})
local counts = api.nvim_create_namespace('writer.toc')
local current = api.nvim_create_namespace('writer.toc.current')

local state -- nil while closed

-- The section being read is the only one that isn't dim
local function follow()
  local row = api.nvim_win_get_cursor(state.source)[1] - 1
  local index = document.heading_at(state.doc, row)
  api.nvim_buf_clear_namespace(state.buf, current, 0, -1)
  if not index then return end
  api.nvim_win_set_cursor(state.win, { index, 0 })
  api.nvim_buf_set_extmark(state.buf, current, index - 1, 0, { line_hl_group = 'WriterCurrent' })
end

local function render()
  local doc = document.read(api.nvim_win_get_buf(state.source))
  local top = 6
  for _, heading in ipairs(doc.headings) do
    top = math.min(top, heading.level)
  end

  local lines, words = {}, {}
  for i, heading in ipairs(doc.headings) do
    words[i] = document.format(heading.words)
    local line = (' '):rep(1 + 2 * (heading.level - top)) .. heading.text
    local room = api.nvim_win_get_width(state.win) - #words[i] - 2
    if vim.fn.strdisplaywidth(line) > room then
      line = vim.fn.strcharpart(line, 0, room - 1) .. '…'
    end
    lines[i] = line
  end
  if #lines == 0 then lines[1] = ' No headings' end

  -- While drafting only a changed heading redraws the list, so the counts stay still
  local drafting = api.nvim_get_mode().mode:sub(1, 1) == 'i'
  if drafting and #doc.headings == #state.doc.headings then
    local same = true
    for i, heading in ipairs(doc.headings) do
      local shown = state.doc.headings[i]
      same = same and heading.text == shown.text and heading.level == shown.level
    end
    if same then
      state.doc = doc
      return
    end
  end

  state.doc = doc
  api.nvim_buf_clear_namespace(state.buf, counts, 0, -1)
  vim.bo[state.buf].modifiable = true
  api.nvim_buf_set_lines(state.buf, 0, -1, false, lines)
  vim.bo[state.buf].modifiable = false
  for i, text in ipairs(words) do
    api.nvim_buf_set_extmark(state.buf, counts, i - 1, 0, {
      virt_text = { { text .. ' ', 'WriterDim' } },
      virt_text_pos = 'right_align',
    })
  end
  follow()
end

local function jump()
  local heading = state.doc.headings[vim.fn.line('.')]
  if not heading then return end
  api.nvim_set_current_win(state.source)
  vim.cmd("normal! m'")
  api.nvim_win_set_cursor(state.source, { heading.row + 1, 0 })
  vim.cmd('normal! zt')
end

--- Columns it takes in the current tab.
function M.width()
  local here = state
    and api.nvim_win_is_valid(state.win)
    and api.nvim_win_get_tabpage(state.win) == api.nvim_get_current_tabpage()
  return here and WIDTH + 1 or 0
end

function M.close()
  if not state then return end
  local win = state.win
  state = nil
  api.nvim_clear_autocmds({ group = group })
  -- the last window can only be left by quitting
  if api.nvim_win_is_valid(win) and not pcall(api.nvim_win_close, win, true) then vim.cmd.quit() end
  require('writer').fit()
end

function M.open()
  if vim.bo.buftype ~= '' then
    return vim.notify('WriterToc needs a document', vim.log.levels.WARN)
  end

  require('writer').colors()
  local source = api.nvim_get_current_win()
  local buf = api.nvim_create_buf(false, true)
  vim.bo[buf].bufhidden = 'wipe'
  vim.bo[buf].filetype = 'writertoc'
  -- Entered and left again: no-neck-pain only notices windows on WinEnter
  local win =
    api.nvim_open_win(buf, true, { split = 'left', win = -1, width = WIDTH, style = 'minimal' })
  for name, value in pairs({
    fillchars = 'eob: ,vert: ',
    statusline = ' ',
    winfixbuf = true,
    winfixwidth = true,
    winhighlight = 'Normal:WriterDim,NormalNC:WriterDim,StatusLine:WriterDim,StatusLineNC:WriterDim',
    wrap = false,
  }) do
    api.nvim_set_option_value(name, value, { win = win, scope = 'local' })
  end
  api.nvim_set_current_win(source)
  state = { win = win, buf = buf, source = source, doc = { headings = {} } }
  render()
  require('writer').fit()

  vim.keymap.set('n', '<CR>', jump, { buffer = buf, desc = 'Go to the heading' })
  vim.keymap.set('n', '<2-LeftMouse>', jump, { buffer = buf, desc = 'Go to the heading' })
  vim.keymap.set('n', 'q', M.close, { buffer = buf, desc = 'Close the table of contents' })

  local function on(events, callback)
    api.nvim_create_autocmd(events, {
      group = group,
      callback = function()
        if api.nvim_get_current_win() == state.source then callback() end
      end,
    })
  end

  api.nvim_create_autocmd('BufEnter', {
    group = group,
    callback = function()
      local entered = api.nvim_get_current_win()
      if vim.bo.buftype ~= '' or api.nvim_win_get_config(entered).relative ~= '' then return end
      state.source = entered
      render()
    end,
  })
  on({ 'TextChanged', 'InsertLeave', 'CursorHoldI', 'WinResized' }, render)
  on({ 'CursorMoved', 'CursorMovedI' }, follow)
  api.nvim_create_autocmd('WinClosed', {
    group = group,
    callback = function(args)
      local closed = tonumber(args.match)
      if closed ~= state.win and closed ~= state.source then return end
      vim.schedule(function()
        if state and (closed == state.win or closed == state.source) then M.close() end
      end)
    end,
  })
end

function M.toggle()
  local here = M.width() > 0
  M.close()
  if not here then M.open() end
end

return M
