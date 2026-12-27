vim.api.nvim_create_user_command('Cheat', function()
  local sheet = vim.api.nvim_get_runtime_file('cheatsheet.md', false)[1]
  if not sheet then
    return vim.notify('Cheat needs a cheatsheet.md in the runtimepath', vim.log.levels.WARN)
  end

  local buf = vim.api.nvim_create_buf(false, true)
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, vim.fn.readfile(sheet))
  vim.bo[buf].bufhidden = 'wipe'
  vim.bo[buf].modifiable = false

  local width = math.min(108, vim.o.columns - 4)
  local height = math.floor(vim.o.lines * 0.8)
  local win = vim.api.nvim_open_win(buf, true, {
    relative = 'editor',
    width = width,
    height = height,
    row = math.floor((vim.o.lines - height) / 2) - 1,
    col = math.floor((vim.o.columns - width) / 2),
    style = 'minimal',
    border = 'rounded',
  })
  vim.bo[buf].filetype = 'markdown'
  for _, key in ipairs({ 'q', '<Esc>' }) do
    vim.keymap.set('n', key, function() vim.api.nvim_win_close(win, true) end, { buffer = buf, nowait = true })
  end
end, { desc = 'Show the keybinding cheat sheet in a popup' })
