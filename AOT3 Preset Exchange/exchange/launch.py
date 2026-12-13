from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import editor
win = editor.tk.Tk()
app = editor.Editor(win)
win.mainloop()
