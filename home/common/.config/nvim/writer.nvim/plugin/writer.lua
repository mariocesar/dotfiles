local cmd = vim.api.nvim_create_user_command

cmd('WriterMode', function() require('writer').toggle() end, { desc = 'Toggle the writing mode' })

cmd('WriterToc', function() require('writer.toc').toggle() end, {
  desc = 'Toggle a sidebar with the headings of the document and their word counts',
})

cmd('WriterSpell', function(o)
  require('writer').spelling(0)
  vim.bo.spelllang = table.concat(o.fargs, ',')
  vim.opt_local.spell = true
  vim.notify('Checking ' .. table.concat(o.fargs, ' and '))
end, {
  nargs = '+',
  complete = function() return require('writer').config.languages end,
  desc = 'Choose the languages to check in this document: es, en, or both',
})

cmd('WriterUnwrap', function(o) require('writer.breaks').unwrap(o.line1, o.line2) end, {
  range = '%',
  desc = 'Turn hard-wrapped paragraphs into one line each, in the document or a selection',
})

cmd('Proofread', function(o) require('writer.proofread').run(o.line1, o.line2) end, {
  range = '%',
  desc = 'Grammar suggestions for the document, or a selection, in the quickfix list',
})
