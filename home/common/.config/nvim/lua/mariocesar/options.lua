local opt = vim.opt

opt.mouse = "a"
opt.cursorline = true
opt.scrolloff = 10
opt.splitbelow = true
opt.splitright = true

opt.ignorecase = true
opt.smartcase = true
opt.inccommand = "split"
opt.grepprg = "rg --vimgrep"

opt.tabstop = 2
opt.shiftwidth = 2
opt.softtabstop = 2
opt.expandtab = true
opt.smartindent = true
opt.breakindent = true
opt.autowrite = true

opt.modelines = 10
opt.swapfile = false
opt.writebackup = false
opt.undofile = true

opt.updatetime = 250
opt.timeoutlen = 300

opt.wildignore = {
  "*/.git/**",
  "*/.idea/**",
  "*/.cache/**",
  "*/*_cache/*",
  "*/__pycache__/",
  "*/node_modules/**",
  "*/venv/**",
  "*/.venv/**",
  "*/tmp/**",
  "*/var/**",
  "*.o",
  "*.so",
  "*.pyc",
  "*.swp",
  "*~",
  "*.zip",
  "*.tar.gz",
  "*.min.*",
  "*.png",
  "*.jpg",
  "*.jpeg",
  "*.gif",
  "*.svg",
  "*DS_Store*",
}

if not vim.g.vscode then
  opt.number = true
  opt.signcolumn = "yes"
  opt.list = true
  opt.listchars = { tab = "▸ ", trail = "·", extends = ">", precedes = "<", nbsp = "␣" }

  -- The default bar already shows problem counts and the ruler; add the branch and LSP progress
  local statusline = vim.api.nvim_get_option_info2("statusline", {}).default
  statusline = statusline:gsub("%%=", "%%( %%{get(b:, 'gitsigns_head', '')}%%)%%=%%( %%{v:lua.vim.lsp.status()}%%)", 1)
  -- A word instead of [+], to notice a session opened without nvim-autosave
  opt.statusline = (statusline:gsub("%%m", "%%#Comment#%%{&modified && empty(&buftype) ? 'unsaved' : &modifiable ? '' : '[-]'}%%*", 1))

  -- Window title in the form: "file - project"
  opt.title = true
  opt.titlestring = "%{expand('%:t') != '' ? expand('%:t') .. ' - ' : ''}%{fnamemodify(getcwd(), ':t')}"
end

-- Clipboard

-- No display over ssh, and nvim's own OSC 52 fallback is skipped once 'clipboard' is set
if vim.env.SSH_TTY then
  local osc52 = require("vim.ui.clipboard.osc52")
  -- Paste from nvim's own register: OSC 52 reads make Ghostty prompt on every `p`
  local function paste()
    return { vim.fn.split(vim.fn.getreg(""), "\n"), vim.fn.getregtype("") }
  end
  vim.g.clipboard = {
    name = "OSC 52",
    copy = { ["+"] = osc52.copy("+"), ["*"] = osc52.copy("*") },
    paste = { ["+"] = paste, ["*"] = paste },
  }
end

-- Resolving the clipboard provider runs external tools; keep it off the startup path
vim.schedule(function()
  opt.clipboard = "unnamedplus"
end)

-- Filetype

vim.filetype.add({ extension = { jinja = "jinja", jinja2 = "jinja", j2 = "jinja" } })
