return {
  {
    'folke/tokyonight.nvim', -- colorscheme
    cond = not vim.g.vscode,
    priority = 1, -- last: gitsigns derives nearly invisible staged signs from it
    config = function() require('mariocesar.theme') end
  },
  'tpope/vim-surround',
  'tpope/vim-repeat',
  'NoahTheDuke/vim-just', -- newer than the copy bundled in the runtime
  {
    'thgrass/tail.nvim', -- :TailEnable follows appended lines while at the bottom
    cmd = { 'TailEnable', 'TailToggle' },
  },
  {
    'mariocesar/beside.nvim', -- :Beside renders the document in a split that follows the cursor
    dev = true,
    cmd = 'Beside',
    cond = not vim.g.vscode,
  },
  {
    -- :WriterMode, my plugin until it earns its own repo
    dir = vim.fn.stdpath('config') .. '/writer.nvim',
    cmd = { 'WriterMode', 'WriterToc', 'WriterSpell', 'WriterUnwrap', 'Proofread' },
    cond = not vim.g.vscode,
    dependencies = { 'shortcuts/no-neck-pain.nvim' },
    opts = { wordlist = '~/.notes/named/writing/words.utf-8.add' },
  },
  {
    dir = vim.fn.stdpath('config') .. '/cheat.nvim',
    cmd = 'Cheat',
  },
  {
    dir = vim.fn.stdpath('config') .. '/procfile.nvim',
    ft = 'procfile',
  },
  {
    'liuchengxu/vim-clap',
    build = ':Clap install-binary!',
    cmd = 'Clap',
    cond = not vim.g.vscode,
    init = function() -- clap reads some of these while loading, before config runs
      vim.g.enable_clap_auto_resize = true
      vim.g.clap_enable_background_shadow = true
      vim.g.clap_enable_icon = 1
      vim.g.clap_search_box_border_style = 'curve'
      vim.g.clap_current_selection_sign = { text = '▌', texthl = 'ClapCurrentSelectionSign', linehl = 'ClapCurrentSelection' }
      vim.g.clap_selected_sign = { text = '●', texthl = 'ClapSelectedSign', linehl = 'ClapSelected' }
      vim.g.clap_fuzzy_match_hl_groups = { { 215, '#ff9e64' } }
      vim.g.clap_provider_dotfiles = {
        source = "fd --type f --hidden --follow --exclude .git . ~/.dotfiles/",
        description = 'Open some dotfile',
        sink = 'e',
        previewer = 'head -n 500 {}'
      }
    end
  },
  {
    'lewis6991/satellite.nvim', -- scrollbar marking git hunks, diagnostics and search matches
    cond = not vim.g.vscode,
    event = { 'BufReadPre', 'BufNewFile' },
    opts = {
      excluded_filetypes = { 'NvimTree' },
    },
  },
  {
    'nvim-tree/nvim-tree.lua',
    cond = not vim.g.vscode,
    lazy = false, -- `nvim some/dir` needs it loaded to show the directory
    dependencies = { 'nvim-tree/nvim-web-devicons' },
    opts = {
      sync_root_with_cwd = true,
      renderer = { highlight_opened_files = 'name' },
      filters = {
        git_ignored = false,
        custom = { '^\\.git$', '^\\.venv$', '^\\..*_cache$', '^__pycache__$' },
      },
      on_attach = function(buf)
        local api = require('nvim-tree.api')
        api.map.on_attach.default(buf)
        vim.keymap.set('n', '<Space>', api.node.open.preview_no_picker, { buffer = buf, desc = 'Preview' })
        -- on release: a press runs in the window that had the focus, and an unmapped double release selects text
        vim.keymap.set('n', '<LeftRelease>', function()
          local node, mouse = api.tree.get_node_under_cursor(), vim.fn.getmousepos()
          local is_root = node and not node.parent
          local on_separator = mouse.line == 0
          local below_last_file = mouse.winrow ~= vim.fn.winline()
          if node and not (is_root or on_separator or below_last_file) then
            api.node.open.preview_no_picker(node)
          end
        end, { buffer = buf, desc = 'Preview' })
        vim.keymap.set('i', '<LeftRelease>', '<Esc><LeftRelease>', { buffer = buf, remap = true })
        vim.keymap.set('n', '<2-LeftMouse>', '<Nop>', { buffer = buf })
        vim.keymap.set('n', '<2-LeftRelease>', function()
          local node = api.tree.get_node_under_cursor()
          local is_file = node and not node.nodes
          if is_file then api.node.open.edit(node) end
        end, { buffer = buf, desc = 'Open' })
      end,
    },
  },
  {
    'lewis6991/gitsigns.nvim',
    cond = not vim.g.vscode,
    config = function()
      require('gitsigns').setup {
        on_attach = function(buf)
          local gs = require('gitsigns')
          -- keep the builtin ]c [c in diff windows
          vim.keymap.set('n', ']c', function()
            if vim.wo.diff then vim.cmd.normal { ']c', bang = true } else gs.nav_hunk('next') end
          end, { buffer = buf, desc = 'Next git hunk' })
          vim.keymap.set('n', '[c', function()
            if vim.wo.diff then vim.cmd.normal { '[c', bang = true } else gs.nav_hunk('prev') end
          end, { buffer = buf, desc = 'Previous git hunk' })
        end,
      }
    end
  },
  {
    'nvim-treesitter/nvim-treesitter',
    branch = 'main',
    cond = not vim.g.vscode,
    lazy = false, -- upstream does not support lazy-loading
    build = ':TSUpdate',
    config = function() require('mariocesar.treesitter') end
  },
  {
    'neovim/nvim-lspconfig',
    cond = not vim.g.vscode,
    event = { 'BufReadPre', 'BufNewFile' },
    dependencies = {
      { 'mason-org/mason.nvim', build = ':MasonUpdate' },
      'mason-org/mason-lspconfig.nvim'
    },
    config = function() require('mariocesar.lsp') end
  },
  {
    -- Ghostty ships ftdetect/ftplugin/syntax for its own config format next to
    -- $GHOSTTY_RESOURCES_DIR on every platform, so no OS-specific path needed.
    dir = (vim.env.GHOSTTY_RESOURCES_DIR or '') .. '/../nvim/site',
    cond = vim.env.GHOSTTY_RESOURCES_DIR ~= nil,
    name = 'ghostty',
    lazy = false,
  },
  {
    'dlyongemallo/diffview-plus.nvim',
    dependencies = {
      'nvim-tree/nvim-web-devicons',
    },
    opts = {
      view = {
        default = {
          layout = 'diff1_inline',
        },
        inline = {
          style = 'unified',
        },
      },
      file_panel = {
        listing_style = 'tree',
        win_config = {
          position = 'left',
          width = 35,
        },
      },
    },
  }
}
