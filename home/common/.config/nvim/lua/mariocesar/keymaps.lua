-- vim.keymap.set with silent as the default
local function map(mode, lhs, rhs, o)
  vim.keymap.set(mode, lhs, rhs, vim.tbl_extend("keep", o or {}, { silent = true }))
end

map("n", "<leader>s", "<cmd>write<cr>", { desc = "Save buffer" })
map("n", "<leader>q", "<cmd>quit<cr>", { desc = "Quit" })
map("n", "<leader>%", "<cmd>vsplit<cr>", { desc = "Split vertical" })
map("n", '<leader>"', "<cmd>split<cr>", { desc = "Split horizontal" })
map("n", "<leader>c", "<cmd>tabnew<cr>", { desc = "New tab" })
map("n", "<leader>n", "<cmd>tabnext<cr>", { desc = "Switch to next tab" })
map("n", "<leader>f", vim.lsp.buf.format, { desc = "Format the current buffer" })
map("n", "<leader>S", [[:%s/\<<C-r><C-w>\>/<C-r><C-w>/gI<Left><Left><Left>]], { desc = "Quickly select, search and replace" })
map("n", "<C-j>", "<C-d>zz", { desc = "Scroll down and center" })
map("n", "<C-k>", "<C-u>zz", { desc = "Scroll up and center" })
map("n", "<esc><esc>", "<cmd>nohlsearch<cr><C-l>", { desc = "Cleanup search highlight and redraw" })
map("n", "J", "mzJ`z", { desc = "Join lines without moving the cursor" })
map("n", "n", "nzzzv", { desc = "Jumps to the next match and center" })
map("n", "N", "Nzzzv", { desc = "Jumps to the previous match and center" })
map("n", "<C-]>", "<cmd>cnext<CR>zz", { desc = "Focus on the next quickfix item" })
map("n", "<C-[>", "<cmd>cprev<CR>zz", { desc = "Focus on the previous quickfix item" })

map("n", "<leader>l", function()
  if vim.fn.getqflist({ winid = 0 }).winid ~= 0 then
    vim.cmd.cclose()
  else
    vim.cmd.copen()
  end
end, { desc = "Toggle the quickfix list" })

map("n", "<leader>e", "<cmd>NvimTreeToggle<cr>", { desc = "Toggle the file tree sidebar" })
map("n", "<leader>ww", "<cmd>WriterMode<cr>", { desc = "Toggle the writing mode" })
map("n", "<leader>ve", "<cmd>Config<cr>", { desc = "Edit init.lua" })
map("n", "<leader>vr", "<cmd>restart<cr>", { desc = "Restart nvim with the same session" })

-- :terminal takes the rest of the line as its command, so `| startinsert` can't chain
map("n", "<leader>t", function()
  vim.cmd("below terminal")
  vim.cmd.startinsert()
end, { desc = "Open a terminal below" })

map("n", "<leader><leader>", "<cmd>Clap buffers<cr>", { desc = "Switch to an open buffer" })
map("n", "<leader>p", "<cmd>Clap files<cr>", { desc = "Navigate files in the current working directory" })
map("n", "<leader>d", "<cmd>Clap dotfiles<cr>", { desc = "Open some dotfile" })
map("n", "<leader>b", "<cmd>Clap blines<cr>", { desc = "Search lines in the current buffer" })
map("n", "<leader>g", "<cmd>Clap grep<cr>", { desc = "Live grep in the project" })
map("n", "<leader>G", "<cmd>Clap grep ++query=<cword><cr>", { desc = "Live grep the word under cursor" })
-- `:` not <cmd>: leaving visual mode first sets the '< '> marks @visual reads
map("v", "<leader>g", ":<C-u>Clap grep ++query=@visual<cr>", { desc = "Live grep the selection" })

map("v", "<", "<gv", { desc = "Keep the selection when indenting" })
map("v", ">", ">gv", { desc = "Keep the selection when indenting" })
map("v", "K", ":m '<-2<CR>gv=gv", { desc = "Move selected line up" })
map("v", "J", ":m '>+1<CR>gv=gv", { desc = "Move selected line down" })

map("t", "<esc><esc>", "<C-\\><C-n>", { desc = "Exit terminal mode" })

map("v", "<C-c>", function()
  vim.api.nvim_command("normal! gvy")
  vim.notify("Copied to clipboard")
end, { desc = "Copy to clipboard" })
map("n", "<D-v>", "a<C-r>+<Esc>", { desc = "Paste" })
map("i", "<D-v>", "<C-r>+", { desc = "Paste" })
map("c", "<D-v>", "<C-r>+", { desc = "Paste" })
