-- Writing mode for markdown: insert mode is for drafting, normal mode for reviewing
local api = vim.api
local breaks = require('writer.breaks')
local document = require('writer.document')
local glyphs = require('writer.glyphs')
local toc = require('writer.toc')

local M = {}

M.config = {
  width = 80,
  zoom = 1.5, -- Neovide only, a terminal keeps its font size
  languages = { 'es', 'en' },
  wordlist = nil, -- where zg saves words, ends in .utf-8.add
  glyphs = {
    ['<<'] = '«',
    ['>>'] = '»',
    ['--'] = '—',
    ['...'] = '…',
  },
}

function M.setup(opts) M.config = vim.tbl_deep_extend('force', M.config, opts or {}) end

local group = api.nvim_create_augroup('writer', {})
local dimmed = api.nvim_create_namespace('writer.dim')

-- No status bar, separators or ~ lines around the text
local blank = {
  fillchars = 'eob: ,vert: ,stl: ,stlnc: ',
  statusline = '%#Normal# ',
  winhighlight = 'StatusLine:Normal,StatusLineNC:Normal,WinSeparator:Normal',
}

local window_options = vim.tbl_extend('error', blank, {
  colorcolumn = '',
  cursorline = false,
  foldcolumn = '0',
  linebreak = true,
  list = true,
  number = false,
  relativenumber = false,
  showbreak = '',
  signcolumn = 'no',
  smoothscroll = true,
  spell = true,
  wrap = true,
})

local global_options = {
  laststatus = 2,
  ruler = false,
  showcmd = false,
  showmode = false,
  showtabline = 0,
}

local arrows = { ['<Left>'] = 'h', ['<Down>'] = 'j', ['<Up>'] = 'k', ['<Right>'] = 'l' }

local state -- nil while the mode is off

local function set_window(options)
  for name, value in pairs(options) do
    api.nvim_set_option_value(name, value, { win = state.win, scope = 'local' })
  end
end

--- Check the buffer in both languages, unless a modeline or :WriterSpell already chose, with a
--- popup for the suggestions.
function M.spelling(buf)
  local wordlist = M.config.wordlist and vim.fs.normalize(M.config.wordlist)
  if wordlist and vim.fn.isdirectory(vim.fs.dirname(wordlist)) == 1 then
    -- edited by hand or synced from another machine
    if vim.fn.getftime(wordlist) > vim.fn.getftime(wordlist .. '.spl') then
      vim.cmd('silent mkspell! ' .. vim.fn.fnameescape(wordlist))
    end
    vim.bo[buf].spellfile = wordlist
  end
  if vim.bo[buf].spelllang == vim.go.spelllang then
    vim.bo[buf].spelllang = table.concat(M.config.languages, ',')
  end
  vim.keymap.set('n', 'z=', function()
    -- 1z= still takes the first one without asking
    if vim.v.count > 0 then return vim.cmd('normal! ' .. vim.v.count .. 'z=') end
    require('writer.suggest').open()
  end, { buffer = buf, desc = 'Choose a suggestion' })
end

-- A dim line at the bottom, gone with the next move
local function remind(key)
  local escape = api.nvim_get_mode().mode:find('^i') and '<Esc>, then ' or ''
  local text = ('Arrows are off, for your own good: %s%s'):format(escape, key)
  api.nvim_echo({ { text, 'WriterDim' } }, false, {})
  api.nvim_create_autocmd({ 'CursorMoved', 'CursorMovedI', 'BufLeave' }, {
    group = api.nvim_create_augroup('writer.remind', {}),
    once = true,
    callback = function() api.nvim_echo({ { '' } }, false, {}) end,
  })
end

-- Window options stick to a buffer after it leaves the window, so they go on when a document
-- enters it and come off before it leaves.
local function style()
  local buf = api.nvim_win_get_buf(state.win)
  if state.saved or vim.bo[buf].buftype ~= '' then return end
  local saved = { buf = buf, window = {} }
  for name in pairs(window_options) do
    saved.window[name] = api.nvim_get_option_value(name, { win = state.win, scope = 'local' })
  end
  saved.textwidth = vim.bo[buf].textwidth
  saved.diagnostics = vim.diagnostic.is_enabled({ bufnr = buf })
  state.saved = saved

  M.spelling(buf)
  vim.bo[buf].textwidth = 0
  vim.diagnostic.enable(false, { bufnr = buf })
  -- in code those keys are operators
  if document.is_prose(buf) then glyphs.attach(buf, M.config.glyphs) end
  -- a paragraph is one long line: move by what's on screen, a count still means real lines
  for _, key in ipairs({ 'j', 'k' }) do
    vim.keymap.set(
      { 'n', 'x' },
      key,
      function() return vim.v.count == 0 and 'g' .. key or key end,
      { buffer = buf, expr = true, desc = 'Move by screen line' }
    )
  end
  -- training wheels, until hjkl is the habit
  for arrow, key in pairs(arrows) do
    vim.keymap.set({ 'n', 'x', 'o', 'i' }, arrow, function()
      vim.schedule(function() remind(key) end)
      return ''
    end, { buffer = buf, expr = true, desc = 'Off: use ' .. key })
  end
  set_window(window_options)
end

local function unstyle()
  local saved = state.saved
  if not saved then return end
  state.saved = nil
  set_window(saved.window)
  if api.nvim_buf_is_valid(saved.buf) then
    api.nvim_buf_clear_namespace(saved.buf, dimmed, 0, -1)
    breaks.hide(saved.buf)
    vim.bo[saved.buf].textwidth = saved.textwidth
    vim.diagnostic.enable(saved.diagnostics, { bufnr = saved.buf })
    glyphs.detach(saved.buf, M.config.glyphs)
    for _, key in ipairs({ 'j', 'k' }) do
      vim.keymap.del({ 'n', 'x' }, key, { buffer = saved.buf })
    end
    for arrow in pairs(arrows) do
      vim.keymap.del({ 'n', 'x', 'o', 'i' }, arrow, { buffer = saved.buf })
    end
  end
end

local function count()
  local doc = document.read(state.saved.buf)
  local heading = doc.headings[document.heading_at(doc, api.nvim_win_get_cursor(state.win)[1] - 1)]
  local text = '%=' .. document.format(doc.words)
  if heading then
    local title = heading.text:gsub('%%', '%%%%')
    text = ('%%<%s%%=%s / %s'):format(
      title,
      document.format(heading.words),
      document.format(doc.words)
    )
  end
  set_window({ statusline = '%#WriterDim#' .. text })
end

local function review()
  if document.is_prose(state.saved.buf) then breaks.show(state.saved.buf) end
  count()
end

-- Dim everything except the paragraph under the cursor
local function dim()
  local buf, row = state.saved.buf, vim.fn.line('.')
  local first, last = vim.fn.line("'{"), vim.fn.line("'}")
  if vim.trim(vim.fn.getline(row)) == '' then
    first, last = row, row
  end
  local opts = { hl_group = 'WriterDim', priority = 200, strict = false }
  api.nvim_buf_set_extmark(
    buf,
    dimmed,
    0,
    0,
    vim.tbl_extend('error', opts, { id = 1, end_row = first - 1, end_col = 0 })
  )
  api.nvim_buf_set_extmark(
    buf,
    dimmed,
    math.min(last, api.nvim_buf_line_count(buf) - 1),
    0,
    vim.tbl_extend(
      'error',
      opts,
      { id = 2, end_row = math.max(last, api.nvim_buf_line_count(buf)), end_col = 0 }
    )
  )
end

function M.colors()
  -- the color of comments without their italics
  local comment = api.nvim_get_hl(0, { name = 'Comment', link = false })
  api.nvim_set_hl(0, 'WriterDim', { fg = comment.fg })
  api.nvim_set_hl(0, 'WriterCurrent', { fg = api.nvim_get_hl(0, { name = 'Normal' }).fg })
end

--- On a narrow screen the text gives way, not the table of contents. no-neck-pain reads the
--- width when it lays the windows out, right after any of them opens, closes or resizes.
function M.fit()
  if state then
    local room = vim.o.columns - toc.width()
    require('no-neck-pain').config.width = math.min(M.config.width + 2, room) -- 2 for the separators
  end
end

function M.start()
  if state then return end
  if vim.bo.buftype ~= '' then
    return vim.notify('WriterMode needs a document', vim.log.levels.WARN)
  end

  -- Other windows stay as they are in their own tab
  local own_tab = vim.fn.winlayout()[1] ~= 'leaf'
  if own_tab then vim.cmd('tab split') end

  M.colors()

  state = { win = api.nvim_get_current_win(), own_tab = own_tab, globals = {} }
  for name, value in pairs(global_options) do
    state.globals[name] = vim.o[name]
    vim.o[name] = value
  end
  if vim.g.neovide then
    state.scale = vim.g.neovide_scale_factor
    vim.g.neovide_scale_factor = state.scale * M.config.zoom
  end
  if vim.fn.exists(':SatelliteDisable') == 2 then vim.cmd.SatelliteDisable() end

  local margins = require('no-neck-pain')
  margins.setup({
    buffers = { bo = { bufhidden = 'wipe' }, wo = blank },
    integrations = { writertoc = { position = 'left' } },
  })
  M.fit()
  margins.enable('writer')
  style()
  review()

  -- The callbacks only act on the document in the writing window
  local function on(events, callback)
    api.nvim_create_autocmd(events, {
      group = group,
      callback = function()
        if api.nvim_get_current_win() == state.win and state.saved then callback() end
      end,
    })
  end

  -- the same rule as nvim-autosave
  on({ 'InsertLeave', 'TextChanged', 'FocusLost', 'BufLeave' }, function()
    if api.nvim_buf_get_name(0) ~= '' then vim.cmd('silent update') end
  end)
  on('BufLeave', unstyle)
  api.nvim_create_autocmd('BufEnter', {
    group = group,
    callback = function()
      style()
      if state.saved then review() end
    end,
  })
  api.nvim_create_autocmd('VimResized', { group = group, callback = M.fit })
  on('CursorMoved', count)
  on('TextChanged', review)
  on('InsertEnter', function()
    set_window({ spell = false, list = false })
    breaks.hide(state.saved.buf)
    dim()
  end)
  on('CursorMovedI', dim)
  on('InsertLeave', function()
    set_window({ spell = true, list = true })
    api.nvim_buf_clear_namespace(state.saved.buf, dimmed, 0, -1)
    review()
  end)
  api.nvim_create_autocmd('WinClosed', {
    group = group,
    pattern = tostring(state.win),
    callback = function()
      unstyle()
      api.nvim_clear_autocmds({ group = group }) -- BufEnter comes before the scheduled stop
      vim.schedule(M.stop)
    end,
  })
end

function M.stop()
  if not state then return end
  api.nvim_clear_autocmds({ group = group })
  local open = api.nvim_win_is_valid(state.win)
  if open then unstyle() end
  for name, value in pairs(state.globals) do
    vim.o[name] = value
  end
  if state.scale then vim.g.neovide_scale_factor = state.scale end
  if vim.fn.exists(':SatelliteEnable') == 2 then vim.cmd.SatelliteEnable() end
  if open then
    if state.own_tab then
      vim.cmd.tabclose(api.nvim_tabpage_get_number(api.nvim_win_get_tabpage(state.win)))
    else
      require('no-neck-pain').disable()
    end
  end
  state = nil
end

function M.toggle()
  if state then return M.stop() end
  M.start()
end

return M
