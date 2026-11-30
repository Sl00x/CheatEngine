import tkinter as tk
from tkinter import font, simpledialog
import re
import math

# --- Color & Gradient Utilities ---
def hex_to_rgb(hex_val):
    if hex_val.startswith("#"): hex_val = hex_val[1:]
    return tuple(int(hex_val[i:i+2], 16) for i in (0, 2, 4))

def rgb_to_hex(rgb):
    return f'#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}'

def interpolate_color(c1, c2, t):
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return rgb_to_hex((r, g, b))

# --- Constants ---
GRID_BG = "#0b0b0b"
NODE_BG = "#1a1a1a"
NODE_BORDER = "#000000"
TEXT_COLOR = "#e0e0e0"

class Node:
    def __init__(self, editor, x, y, title, inputs=None, outputs=None, node_type="Action", value=None):
        self.editor = editor
        self.canvas = editor.canvas
        self.x = int(x)
        self.y = int(y)
        self.title = title
        self.inputs = inputs or []
        self.outputs = outputs or []
        self.node_type = node_type
        self.value = value
        
        # Styles
        self.title_font = font.Font(family="Segoe UI", size=9, weight="bold")
        self.pin_font = font.Font(family="Segoe UI", size=8)
        
        # Sizing
        try:
            max_text_w = self.title_font.measure(title.upper()) + 40
            for inp in self.inputs:
                max_text_w = max(max_text_w, self.pin_font.measure(inp) + 40)
            for outp in self.outputs:
                max_text_w = max(max_text_w, self.pin_font.measure(outp) + 40)
            self.width = max(140, max_text_w)
        except tk.TclError:
            self.width = 160

        self.header_height = 28
        self.pin_spacing = 24
        self.bottom_padding = 12
        self.content_height = max(len(self.inputs), len(self.outputs)) * self.pin_spacing + 16
        self.content_height = max(len(self.inputs), len(self.outputs)) * self.pin_spacing + 16
        
        # Adjust height for multiline values (like Table Literal)
        if self.title == "Table Literal" and self.value:
             lines = self.value.count('\n') + 1
             self.height = self.header_height + self.content_height + self.bottom_padding + (lines * 15)
        else:
             self.height = self.header_height + self.content_height + self.bottom_padding
        
        self.tag = f"node_{id(self)}"
        self._set_colors()
        self.draw()

    def _set_colors(self):
        # Gradient Start/End colors based on type
        if self.node_type == "Event": 
            self.grad_top = "#D42A2A" # Red
            self.grad_bot = "#600505"
        elif self.node_type == "Variable" or self.node_type == "Member": 
            self.grad_top = "#00B4B4" # Cyan
            self.grad_bot = "#004040"
        elif self.node_type == "Table":
            self.grad_top = "#FF9800" # Orange
            self.grad_bot = "#E65100"
        elif self.node_type == "Math": 
            self.grad_top = "#4CAF50" # Green
            self.grad_bot = "#1B5E20"
        elif self.node_type == "Flow": 
            self.grad_top = "#757575" # Grey
            self.grad_bot = "#212121"
        elif self.title == "Print":
            self.grad_top = "#4fc3f7" # Light Blue
            self.grad_bot = "#0277bd"
        else:
            self.grad_top = "#5c6bc0" # Indigo
            self.grad_bot = "#1a237e"

    def draw(self):
        self.canvas.delete(self.tag)
        
        # 1. Shadow (Offset dark rect)
        offset = 5
        chamfer = 0
        
        def chamfered_poly(x, y, w, h, c):
            return [
                x+c, y, x+w-c, y, x+w, y+c, x+w, y+h-c,
                x+w-c, y+h, x+c, y+h, x, y+h-c, x, y+c
            ]
        
        self.canvas.create_polygon(
            chamfered_poly(self.x+offset, self.y+offset, self.width, self.height, chamfer),
            fill="#050505", stipple="gray25", tags=(self.tag, "node", "drag")
        )
        
        # 2. Main Body (Dark futuristic background)
        self.canvas.create_polygon(
            chamfered_poly(self.x, self.y, self.width, self.height, chamfer),
            fill=NODE_BG, outline=NODE_BORDER, width=0,
            tags=(self.tag, "node", "drag")
        )
        
        # 3. Header Gradient
        # Draw horizontal lines for smooth vertical gradient
        steps = 15
        for i in range(steps):
            t = i / (steps - 1)
            color = interpolate_color(self.grad_top, self.grad_bot, t)
            y1 = self.y + i * (self.header_height / steps)
            y2 = self.y + (i+1) * (self.header_height / steps)
            
            # Masking is hard in Tkinter, simply draw rects inside the chamfer area
            # Top row needs adjustment for chamfer
            x_start = self.x
            x_end = self.x + self.width
            
            if i < (chamfer / (self.header_height/steps)): # Approximate corner clamp
                # Simplified: Just draw rect, it covers corners. 
                # Better: Draw Polygon for header or just live with square top for gradient logic
                pass
            
            self.canvas.create_rectangle(
                 x_start, y1, x_end, y2, 
                 fill=color, outline=color, tags=(self.tag, "node", "drag")
            )

        # 4. Header Chamfer Mask (Cleanup corners)
        # Draw background color triangles to "cut" the corners visually if needed, 
        # or better: Draw a Header Polygon on top?
        # Let's just draw an outline Polygon for the whole node to clean edges
        # Standard Outline
        self.canvas.create_polygon(
            chamfered_poly(self.x, self.y, self.width, self.height, chamfer),
            fill="", outline="#333333", width=1,
            tags=(self.tag, "node", "drag"), smooth=False
        )

        # Selection Outline
        self.canvas.create_polygon(
            chamfered_poly(self.x-2, self.y-2, self.width+4, self.height+4, chamfer),
            fill="", outline="#00E676", width=2, state="hidden",
            tags=(self.tag, f"selection&&{self.tag}"), smooth=False
        )
        
        # 5. Gloss Line (Top highlight)
        self.canvas.create_line(
            self.x+chamfer, self.y+2, self.x+self.width-chamfer, self.y+2,
            fill="#ffffff", stipple="gray50", width=1, tags=(self.tag, "node", "drag")
        )

        # 6. Title
        self.canvas.create_text(
            self.x + 10, self.y + 14,
            text=self.title.upper(), fill="white", anchor="w",
            font=self.title_font,
            tags=(self.tag, "node", "drag")
        )
        
       
        if self.value:
             display_val = str(self.value)
             if len(display_val) > 20 and self.title != "Table Literal": display_val = display_val[:17] + "..."
             
             self.canvas.create_text(
                self.x + self.width - 10, self.y + 14,
                text=display_val, fill="#cccccc", anchor="e",
                font=self.pin_font, tags=(self.tag, "node", "drag")
            )
             
             # Draw full value body for Table Literals?
             if self.title == "Table Literal":
                  self.canvas.create_text(
                    self.x + 10, self.y + self.header_height + self.content_height,
                    text=str(self.value), fill="#888888", anchor="nw",
                    font=font.Font(family="Consolas", size=8), tags=(self.tag, "node", "drag")
                )
            
        # 7. Separator
        self.canvas.create_line(
            self.x, self.y + self.header_height, 
            self.x + self.width, self.y + self.header_height,
            fill="#000000", width=2, tags=(self.tag, "node", "drag")
        )

        # 8. Pins
        current_y = self.y + self.header_height + 14
        for i, inp in enumerate(self.inputs):
            self._draw_pin(self.x, current_y, inp, True, i)
            current_y += self.pin_spacing
            
        start_y = self.y + self.header_height + 14
        for i, outp in enumerate(self.outputs):
            py = start_y + i * self.pin_spacing
            self._draw_pin(self.x + self.width, py, outp, False, i)
            
        self.editor.tag_to_node[self.tag] = self

    def _draw_pin(self, x, y, pin_type, is_input, index):
        # Neon Colors
        colors = {
            "Exec": "#ffffff", 
            "Boolean": "#ff1744", # Red
            "True": "#ff1744", "False": "#ff1744",
            "String": "#d500f9", # Purple
            "Value": "#d500f9",
            "Number": "#00e676", # Green
            "Float": "#00e676", "Integer": "#00b0ff"
        }
        color = colors.get(pin_type, "#b0bec5")
        is_exec = pin_type in ["Exec", "Loop", "Completed"]
        
        tags = (self.tag, "pin", "pin_in" if is_input else "pin_out", f"pin_in_{index}" if is_input else f"pin_out_{index}")
        
        # Draw Pin Geometry
        # Inputs: Overlap left edge. Outputs: Overlap right edge.
        # But for cleanliness, we place them just inside.
        
        draw_x = x + (6 if is_input else -6)
        
        if is_exec:
            # Triangle Arrow
            s = 4
            pts = [draw_x-s, y-s, draw_x+s, y, draw_x-s, y+s]
            self.canvas.create_polygon(pts, fill=color, outline=color, tags=tags)
        else:
            # Circle
            r = 4
            self.canvas.create_oval(draw_x-r, y-r, draw_x+r, y+r, fill=NODE_BG, outline=color, width=2, tags=tags)
            self.canvas.create_oval(draw_x-2, y-2, draw_x+2, y+2, fill=color, outline="", tags=tags)

        # Label
        text_x = x + (14 if is_input else -14)
        anchor = "w" if is_input else "e"
        if not is_exec or pin_type not in ["Exec"]:
            self.canvas.create_text(
                text_x, y,
                text=pin_type, fill="#9e9e9e", anchor=anchor,
                font=self.pin_font, tags=tags
            )

    def move(self, dx, dy):
        self.x += dx
        self.y += dy
        self.canvas.move(self.tag, dx, dy)
        self.editor.update_lines(self)

    def get_pin_pos(self, index, is_input):
        start_y = self.y + self.header_height + 14
        py = start_y + index * self.pin_spacing
        draw_x = self.x + (6 if is_input else self.width - 6)
        return (draw_x, py)
        
    def set_selected(self, selected):
        state = "normal" if selected else "hidden"
        # We need to find the item with tag "selection" AND self.tag
        # Since tags are shared, it's safer to store the item ID if possible, 
        # but searching by tags tuple is okay in small sets.
        # Better: Give it a unique tag loop.
        self.canvas.itemconfigure(f"selection&&{self.tag}", state=state)

class NodeEditor(tk.Frame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.configure(bg=GRID_BG) 
        
        # Grid Layout for pro alignment
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        
        self.canvas = tk.Canvas(self, bg=GRID_BG, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        
        self.v_scroll = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.v_scroll.grid(row=0, column=1, sticky="ns")
        
        self.h_scroll = tk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.h_scroll.grid(row=1, column=0, sticky="ew")
        
        self.canvas.configure(xscrollcommand=self.h_scroll.set, yscrollcommand=self.v_scroll.set)
        
        self.nodes = []
        self.connections = [] 
        self.tag_to_node = {}
        self.drag_data = {"x": 0, "y": 0, "node": None}
        self.wire_drag = {"start_node": None, "start_pin": None, "line": None}
        self._init_grid_pattern()
        
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._show_context_menu)
        
        self.context_menu = tk.Menu(self, tearoff=0, bg="#2d2d2d", fg="white", activebackground="#007acc")
        self._setup_context_menu()
        self.last_click_pos = (0, 0)
        self.selected_nodes = set()
        self.current_action = None # "pan", "drag_node", "drag_wire"
        self.zoom_scale = 1.0
        
        # Bindings for Pan/Zoom/Delete
        self.canvas.bind("<ButtonPress-2>", self._start_pan_mmb) # Middle Click
        self.canvas.bind("<B2-Motion>", self._pan)
        self.canvas.bind("<ButtonRelease-2>", self._end_pan)
        self.canvas.bind("<MouseWheel>", self._zoom)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.bind_all("<Delete>", self._delete_selection)

    def _start_pan_mmb(self, event):
        self.current_action = "pan"
        self.canvas.scan_mark(event.x, event.y)
    
    def _start_pan(self, event):
        # Helper for left click pan
        self.current_action = "pan"
        self.canvas.scan_mark(event.x, event.y)
        
    def _pan(self, event):
        if self.current_action == "pan":
             self.canvas.scan_dragto(event.x, event.y, gain=1)
             
    def _end_pan(self, event):
        self.current_action = None
        
    def _zoom(self, event):
        # Scale factor
        factor = 1.1 if event.delta > 0 else 0.9
        
        # Limit zoom
        new_scale = self.zoom_scale * factor
        if new_scale < 0.2 or new_scale > 3.0: return
        
        self.zoom_scale = new_scale
        
        # Scale Canvas Items
        self.canvas.scale("all", event.x, event.y, factor, factor)
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        
        # Scale Fonts and Node State
        self._update_fonts()
        
        # KEY FIX: Update Logical Coordinates to match Visual Scale
        for node in self.nodes:
            # Scale Position relative to mouse origin
            node.x = (node.x - event.x) * factor + event.x
            node.y = (node.y - event.y) * factor + event.y
            
            # Scale Dimensions
            node.width *= factor
            node.height *= factor
            
            # Scale Constants (spacing etc)
            node.header_height *= factor
            node.pin_spacing *= factor
            
        # Re-sync any active drag data if necessary
        # (If we zoom while dragging, drag_data needs update? simpler to just ignoring for now)
        
    def _update_fonts(self):
        # Calculate new sizes
        title_size = max(4, int(9 * self.zoom_scale))
        pin_size = max(3, int(8 * self.zoom_scale))
        
        # Create new fonts (efficiently)
        new_title_font = font.Font(family="Segoe UI", size=title_size, weight="bold")
        new_pin_font = font.Font(family="Segoe UI", size=pin_size)
        
        # Update text items
        # We need tags to identify title vs pin text vs values
        # We added 'node' tag to titles.
        # We added specific tags to pins.
        
        # It's expensive to search all items.
        # Faster: Iterate nodes and update their own font references?
        # Tkinter font objects update live if we configure them? 
        # No, because multiple nodes might need same font logic. 
        # But we create new font objects in Node `__init__`.
        # Let's iterate nodes.
        
        for node in self.nodes:
            node.title_font.configure(size=title_size)
            node.pin_font.configure(size=pin_size)
            # Re-configuring the font object updates the canvas text automatically if used!
            # BUT: Node.__init__ creates unique font instances per Node?
            # Yes: self.title_font = font.Font(...)
            # So updating node.title_font updates that node's text. Perfect.
            pass

    def _delete_selection(self, event):
        if not self.selected_nodes: return
        
        # Copy set to avoid modification during iteration
        for node in list(self.selected_nodes):
            self.delete_node(node)
        self.selected_nodes.clear()
            
    def delete_node(self, node):
        # Remove connections
        to_remove = []
        for conn in self.connections:
            na, pa, nb, pb, l1, l2 = conn
            if na == node or nb == node:
                to_remove.append(conn)
        
        for conn in to_remove:
            self.canvas.delete(conn[4]) # l1
            self.canvas.delete(conn[5]) # l2
            self.connections.remove(conn)
            
        # Remove node graphics
        self.canvas.delete(node.tag)
        if node in self.nodes:
            self.nodes.remove(node)
        del node
        
    def select_node(self, node, add=False):
        if not add:
             self.deselect_all()
        
        self.selected_nodes.add(node)
        node.set_selected(True)
        
    def deselect_all(self):
        for n in self.selected_nodes:
            n.set_selected(False)
        self.selected_nodes.clear()
        
    def deselect_node(self, node=None):
        if node:
            node.set_selected(False)
            self.selected_nodes.discard(node)
        else:
            self.deselect_all()
            
    def _on_double_click(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        items = self.canvas.find_closest(x, y, halo=5)
        if not items: return
        
        tags = self.canvas.gettags(items[0])
        node = None
        for tag in tags:
            if tag.startswith("node_"): node = self.tag_to_node.get(tag); break
            
        if node and node.value is not None:
             # Edit Value
             new_val = simpledialog.askstring("Edit Value", f"Enter new value for {node.title}:", initialvalue=str(node.value), parent=self)
             if new_val is not None:
                 node.value = new_val
                 node.draw() # Redraw to update text
                 self._update_fonts() # Ensure font scale is reapplied after redraw
        
    def _init_grid_pattern(self):
        w, h = 10000, 10000
        self.canvas.configure(scrollregion=(-w/2, -h/2, w/2, h/2))
        
        # Dotted Grid (Futuristic)
        # Major
        for i in range(-5000, 5000, 128):
            self.canvas.create_line(i, -5000, i, 5000, fill="#222", width=2, tags="grid")
            self.canvas.create_line(-5000, i, 5000, i, fill="#222", width=2, tags="grid")
        # Minor
        for i in range(-5000, 5000, 32):
            if i % 128 != 0:
                self.canvas.create_line(i, -5000, i, 5000, fill="#151515", width=1, tags="grid", dash=(2, 4))
                self.canvas.create_line(-5000, i, 5000, i, fill="#151515", width=1, tags="grid", dash=(2, 4))
                
        self.canvas.tag_lower("grid")
        self.canvas.xview_moveto(0.45)
        self.canvas.yview_moveto(0.45)

    def _show_context_menu(self, event):
        self.context_menu.post(event.x_root, event.y_root)

    def _setup_context_menu(self):
        # Event Menu
        evt_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Events / Functions", menu=evt_menu)
        evt_menu.add_command(label="Event: OnStart", command=lambda: self.add_node("Event: OnStart", [], ["Exec"], "Event"))
        evt_menu.add_command(label="Function Definition", command=lambda: self.add_node("Function", [], ["Exec", "Arg1"], "FunctionDef", value="MyFunc"))
        evt_menu.add_command(label="Return", command=lambda: self.add_node("Return", ["Exec", "Value"], [], "Flow"))
        evt_menu.add_command(label="Call Function", command=lambda: self.add_node("Call", ["Exec", "Arg1"], ["Exec", "Result"], "Call", value="MyFunc"))
        
        self.context_menu.add_separator()
        
        flow_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Flow Control", menu=flow_menu)
        flow_menu.add_command(label="Branch (If)", command=lambda: self.add_node("If", ["Exec", "Condition"], ["True", "False"], "Flow"))
        flow_menu.add_command(label="While Loop", command=lambda: self.add_node("While", ["Exec", "Condition"], ["Loop", "Completed"], "Flow"))
        flow_menu.add_command(label="For Loop (Pairs)", command=lambda: self.add_node("For Pairs", ["Exec", "Table"], ["Loop", "Key", "Value", "Completed"], "Flow"))
        
        
        var_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Variables", menu=var_menu)
        var_menu.add_command(label="Set Variable", command=lambda: self.add_node("Set Variable", ["Exec", "Value"], ["Exec"], "Variable", value="MyVar"))
        var_menu.add_command(label="Get Variable", command=lambda: self.add_node("Get Variable", [], ["Value"], "Variable", value="MyVar"))
        var_menu.add_separator()
        var_menu.add_command(label="Define Local", command=lambda: self.add_node("Define Local", ["Value"], ["Exec"], "Variable", value="myLocal"))
        var_menu.add_command(label="Create Table", command=lambda: self.add_node("Create Table", ["Value1", "Value2"], ["Table"], "Table"))
        var_menu.add_command(label="Table Literal", command=lambda: self.add_node("Table Literal", [], ["Table"], "Table", value="{}"))
        var_menu.add_command(label="Get Member", command=lambda: self.add_node("Get Member", ["Object"], ["Value"], "Member", value="key"))
        var_menu.add_command(label="Set Member", command=lambda: self.add_node("Set Member", ["Exec", "Object", "Value"], ["Exec"], "Member", value="key"))
        
        math_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Math", menu=math_menu)
        math_menu.add_command(label="Equal (==)", command=lambda: self.add_node("Equal", ["A", "B"], ["Result"], "Math"))
        math_menu.add_command(label="Add (+)", command=lambda: self.add_node("Add", ["A", "B"], ["Result"], "Math"))
        math_menu.add_command(label="Concatenate", command=lambda: self.add_node("Concat", ["A", "B"], ["Result"], "Math"))
        
        val_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Values", menu=val_menu)
        val_menu.add_command(label="String Literal", command=lambda: self.add_node("String", [], ["Value"], "Value", value="Text"))
        val_menu.add_command(label="Number Literal", command=lambda: self.add_node("Number", [], ["Value"], "Value", value="0"))
        
        self.context_menu.add_separator()
        
        # --- LUA ENGINE API ---
        mem_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Memory", menu=mem_menu)
        mem_menu.add_command(label="Read Integer", command=lambda: self.add_node("ReadInt", ["Address"], ["Value"], "Value"))
        mem_menu.add_command(label="Write Integer", command=lambda: self.add_node("WriteInt", ["Exec", "Address", "Value"], ["Exec"]))
        mem_menu.add_command(label="Read Float", command=lambda: self.add_node("ReadFloat", ["Address"], ["Value"], "Value"))
        mem_menu.add_command(label="Write Float", command=lambda: self.add_node("WriteFloat", ["Exec", "Address", "Value"], ["Exec"]))
        mem_menu.add_command(label="Read Double", command=lambda: self.add_node("ReadDouble", ["Address"], ["Value"], "Value"))
        mem_menu.add_command(label="Write Double", command=lambda: self.add_node("WriteDouble", ["Exec", "Address", "Value"], ["Exec"]))
        mem_menu.add_command(label="Read Byte", command=lambda: self.add_node("ReadByte", ["Address"], ["Value"], "Value"))
        mem_menu.add_command(label="Write Byte", command=lambda: self.add_node("WriteByte", ["Exec", "Address", "Value"], ["Exec"]))
        mem_menu.add_command(label="Read String", command=lambda: self.add_node("ReadString", ["Address"], ["Value"], "Value"))
        mem_menu.add_command(label="Write String", command=lambda: self.add_node("WriteString", ["Exec", "Address", "Value"], ["Exec"]))
        
        draw_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Drawing", menu=draw_menu)
        draw_menu.add_command(label="Draw Text", command=lambda: self.add_node("DrawText", ["Exec", "Text", "X", "Y", "Color", "Size"], ["Exec"]))
        draw_menu.add_command(label="Draw Rect", command=lambda: self.add_node("DrawRect", ["Exec", "X", "Y", "W", "H", "Color", "Filled"], ["Exec"]))
        
        scr_menu = tk.Menu(self.context_menu, tearoff=0, bg="#2d2d2d", fg="white")
        self.context_menu.add_cascade(label="Screen", menu=scr_menu)
        scr_menu.add_command(label="Get Screen Width", command=lambda: self.add_node("GetScreenWidth", [], ["Value"], "Value"))
        scr_menu.add_command(label="Get Screen Height", command=lambda: self.add_node("GetScreenHeight", [], ["Value"], "Value"))
        
        self.context_menu.add_separator()
        self.context_menu.add_command(label="Print String", command=lambda: self.add_node("Print", ["Exec", "String"], ["Exec"]))
        
    def _find_free_pos(self, x, y, width=200, height=150):
        # simple collision avoidance
        # spiral search or just simple linear offset
        attempts = 0
        while attempts < 50:
            collision = False
            for node in self.nodes:
                # Simple AABB check
                if (abs(node.x - x) < width + 20) and (abs(node.y - y) < height + 20):
                    collision = True
                    break
            if not collision:
                return x, y
            
            x += 20
            y += height + 20
            attempts += 1
        return x, y

    def add_node(self, title, inputs, outputs, node_type="Action", x=None, y=None, value=None):
        if x is None: 
            x = self.canvas.canvasx(self.winfo_width()/2)
            y = self.canvas.canvasy(self.winfo_height()/2)
            if self.last_click_pos != (0,0): x, y = self.last_click_pos
        
        # Avoid collision
        x, y = self._find_free_pos(x, y)
        
        node = Node(self, x, y, title, inputs, outputs, node_type, value)
        self.nodes.append(node)
        return node

    def _on_press(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        self.last_click_pos = (x, y)
        self.drag_data["x"], self.drag_data["y"] = x, y
        
        # Use overlapping to prioritize pins over node body
        items = self.canvas.find_overlapping(x-10, y-10, x+10, y+10)
        
        if not items: 
            # Clicked empty space? Start panning
            self._start_pan(event) 
            self.deselect_all()
            return

        # Adjust halo for zoom (larger halo when zoomed out to grab small things)
        halo_adj = max(10, 10 / self.zoom_scale)
        
        # Priority: Pin > Node
        target_item = items[-1] # Default to top-most
        # Check for pins with adjusted halo if needed, or rely on find_overlapping providing enough candidates
        # Re-query with adjusted area if needed? 
        # find_overlapping(x-10...) was hardcoded. Let's scale it.
        
        search_r = 10 / self.zoom_scale
        items = self.canvas.find_overlapping(x-search_r, y-search_r, x+search_r, y+search_r)
        
        if not items: 
             self._start_pan(event); self.deselect_node(); return

        target_item = items[-1]
        for item in reversed(items):
            tags = self.canvas.gettags(item)
            if "pin" in tags:
                target_item = item
                break
        
        tags = self.canvas.gettags(target_item)
        node = None
        for tag in tags:
            if tag.startswith("node_"):
                node = self.tag_to_node.get(tag)
                break
                
        if "pin" in tags and node:
            is_input = "pin_in" in tags
            pin_idx = -1
            for t in tags:
                if t.startswith("pin_out_") or t.startswith("pin_in_"):
                    pin_idx = int(t.split("_")[-1])
                    break
            
            if pin_idx >= 0:
                self.wire_drag["start_node"] = node
                self.wire_drag["start_pin"] = pin_idx
                self.wire_drag["is_input"] = is_input
                self.current_action = "drag_wire"
                self.wire_drag["line"] = self.canvas.create_line(
                    x, y, x, y, fill="white", width=2, dash=(2,2))
            return
            
        if "node" in tags and node:
            self.drag_data["node"] = node
            self.current_action = "drag_node"
            self.canvas.tag_raise(node.tag)
            
            # Multi-Selection Logic on Press
            is_multi = (event.state & 0x0001) or (event.state & 0x0004) # Shift(1) or Ctrl(4)
            if is_multi:
                if node in self.selected_nodes:
                    self.deselect_node(node)
                else:
                    self.select_node(node, add=True)
            else:
                if node not in self.selected_nodes:
                    self.select_node(node, add=False)


    def _on_drag(self, event):
        # Improved Panning Handling
        if self.current_action == "pan": # Check explicit state
             self._pan(event)
             return

        # If we are dragging a node, or wire, ensure we don't accidentally pan
        if self.drag_data["node"] or self.wire_drag["line"]:
             pass
        else:
             # If no action started but we are dragging empty space (maybe left click drag on empty space)
             # Start pan now if not already started?
             # Ideally _on_press determines the action.
             pass

        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        dx, dy = x - self.drag_data["x"], y - self.drag_data["y"]
        self.drag_data["x"], self.drag_data["y"] = x, y
        
        if self.wire_drag["line"]:
            coords = self.canvas.coords(self.wire_drag["line"])
            self.canvas.coords(self.wire_drag["line"], coords[0], coords[1], x, y)
            return
            
        if self.drag_data["node"]:
            # Move ALL selected nodes
            if self.drag_data["node"] in self.selected_nodes:
                 for n in self.selected_nodes:
                     n.move(dx, dy)
            else:
                 self.drag_data["node"].move(dx, dy)


    def is_type_compatible(self, out_type, in_type):
        exec_types = ["Exec", "True", "False", "Loop", "Completed"]
        is_out_exec = out_type in exec_types
        is_in_exec = in_type in exec_types
        
        # Must match: Exec-Exec or Value-Value
        if is_out_exec != is_in_exec:
            return False
            
        return True

    def _on_release(self, event):
        if self.wire_drag["line"]:
            x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
            # Use overlapping to find pins reliably
            items = self.canvas.find_overlapping(x-10, y-10, x+10, y+10)
            
            # Adjusted search for zoom
            search_r = 10 / self.zoom_scale
            items = self.canvas.find_overlapping(x-search_r, y-search_r, x+search_r, y+search_r)
            
            target_node = None
            found_pin_tags = None
            
            # Find the first item that is a pin (searching from top to bottom)
            for item in reversed(items):
                tags = self.canvas.gettags(item)
                if "pin" in tags:
                    found_pin_tags = tags
                    break
            
            if found_pin_tags:
                tags = found_pin_tags
                for tag in tags:
                    if tag.startswith("node_"): target_node = self.tag_to_node.get(tag); break
                
                if target_node:
                    is_in = "pin_in" in tags
                    pin_idx = -1
                    for t in tags:
                        if t.startswith("pin_in_") or t.startswith("pin_out_"):
                            pin_idx = int(t.split("_")[-1]); break
                    
                    if pin_idx >= 0 and is_in != self.wire_drag["is_input"]:
                        n1 = self.wire_drag["start_node"]
                        p1 = self.wire_drag["start_pin"]
                        n2 = target_node
                        p2 = pin_idx
                        
                        # Check compatibility
                        type1 = n1.inputs[p1] if self.wire_drag["is_input"] else n1.outputs[p1]
                        type2 = n2.inputs[p2] if is_in else n2.outputs[p2]
                        
                        # Determine which is output and which is input for type check
                        out_type = type2 if not is_in else type1
                        in_type = type2 if is_in else type1
                        
                        
                        if self.is_type_compatible(out_type, in_type):
                             if self.wire_drag["is_input"]: self.connect(n2, p2, n1, p1)
                             else: self.connect(n1, p1, n2, p2)
                            
            self.canvas.delete(self.wire_drag["line"])
            self.wire_drag = {"start_node": None, "start_pin": None, "line": None}
            return
        
        # Clicked on node? Select it.
        if self.drag_data["node"]:
            # Check for Multi-select modifier (Shift or Control)
            is_multi = (event.state & 0x0001) or (event.state & 0x0004) # Shift (1) or Control (4) usually
            # On Windows, Ctrl is often 0x0004 or similar. Shift is 0x0001. 
            # We'll trust standard Tkinter state masks or just assume add=True if dragging implies selection logic?
            # Actually, standard selection usually happens on Press, not Release.
            # But here we select on Release to avoid deselecting when dragging?
            # Let's move selection logic to Press or keep here but refine.
            # Simplified: Click = Select. Ctrl+Click = Toggle.
            
            # Since we are in Release, we might have just finished a drag.
            # If we dragged, we keep selection.
            # If we didn't drag (click), we update selection.
            
            # For now, let's just ensure the node we interacted with is selected.
            # Multi-select logic is better in _on_press.
            pass
            
        if self.current_action == "pan":
             self._end_pan(event)
             
        self.current_action = None


    def connect(self, node_a, pin_a, node_b, pin_b):
        if node_a == node_b: return 
        
        color = "#ffffff"
        try:
            out_name = node_a.outputs[pin_a]
            if out_name in ["Boolean"]: color = "#ff1744"
            elif out_name in ["String", "Value"]: color = "#d500f9"
            elif out_name in ["Number", "Result", "A", "B"]: color = "#00e676"
        except (KeyError, IndexError, AttributeError): pass

        # Create 2 Lines (Shadow + Core) using tag grouping
        tag = f"link_{id(node_a)}_{pin_a}_{id(node_b)}_{pin_b}"
        
        # Shadow/Glow
        l1 = self.canvas.create_line(0,0,0,0, fill=color, width=4, smooth=True, stipple="gray50", tags=tag)
        # Core
        l2 = self.canvas.create_line(0,0,0,0, fill=color, width=2, smooth=True, tags=tag)
        
        self.connections.append((node_a, pin_a, node_b, pin_b, l1, l2))
        self._update_single_line(node_a, pin_a, node_b, pin_b, l1, l2)

    def _update_single_line(self, na, pa, nb, pb, l1, l2):
        x1, y1 = na.get_pin_pos(pa, False)
        x2, y2 = nb.get_pin_pos(pb, True)
        
        # Improved Bezier Control Points
        # Dist = horizontal gap * factor + vertical gap * small_factor
        # This makes the curve "push" out more for distant vertical connections
        dist = abs(x2 - x1) * 0.5 + abs(y2 - y1) * 0.1
        dist = max(dist, 50)
        
        cx1 = x1 + dist
        cy1 = y1
        cx2 = x2 - dist
        cy2 = y2
        
        # High quality splinesteps for smooth curve
        coords = (x1, y1, cx1, cy1, cx2, cy2, x2, y2)
        
        # Shadow/Glow (Simulated bloom with wider semi-transparent line)
        # Thinner and smoother
        w_l1 = max(2, 4 * self.zoom_scale)
        w_l2 = max(1, 1.5 * self.zoom_scale)
        
        self.canvas.itemconfigure(l1, width=w_l1, stipple="", capstyle="round", joinstyle="round", smooth=True, splinesteps=36)
        # Core (Bright thin line)
        self.canvas.itemconfigure(l2, width=w_l2, capstyle="round", joinstyle="round", smooth=True, splinesteps=36)
        
        self.canvas.coords(l1, *coords)
        self.canvas.coords(l2, *coords)

    def update_lines(self, node):
        for conn in self.connections:
            na, pa, nb, pb, l1, l2 = conn
            if na == node or nb == node:
                self._update_single_line(na, pa, nb, pb, l1, l2)

    # --- Persistence Logic ---
    def to_lua(self):
        lines = ["-- Generated from Visual Nodes", ""]
        
        # 1. Globals and Tables (TODO: Better way to define globals visually?)
        # For now, we assume user might have "Create Table" nodes connected to nothing just to generate code? 
        # Or we rely on "OnStart" to initialize globals.
        
        # 2. Functions
        # Only iterate actual Function Definitions
        func_nodes = [n for n in self.nodes if n.node_type == "FunctionDef" or (n.node_type == "Event" and n.title != "Event: OnStart")]
        func_nodes.sort(key=lambda n: n.title)
        
        for func in func_nodes:
            pos_tag = f" -- @Pos({int(func.x)}, {int(func.y)})"
            if func.node_type == "Event":
                # Existing Event Logic
                name = func.title.replace("Event: ", "")
                params = func.outputs[1:]
                param_str = ", ".join(params)
                lines.append(f"\nfunction {name}({param_str}){pos_tag}")
                lines.append(self._generate_flow(func))
                lines.append("end")
            else:
                # Custom Function Definition
                name = func.value or "MyFunc"
                # For FunctionDef, Outputs are arguments for the body context
                # Inputs: Exec (entry). Output[0]: Exec (body start). Outputs[1..]: Args
                params = func.outputs[1:] 
                param_str = ", ".join(params)
                lines.append(f"\nfunction {name}({param_str}){pos_tag}")
                # Use indent for body
                lines.append(self._generate_flow(func))
                lines.append("end")

        # 3. Main Entry (OnStart)
        on_start = next((n for n in self.nodes if n.title == "Event: OnStart"), None)
        if on_start:
            pos_tag = f" -- @Pos({int(on_start.x)}, {int(on_start.y)})"
            lines.append(f"\n-- Global / OnStart{pos_tag}")
            lines.append(self._generate_flow(on_start))
            
        return "\n".join(lines)

    def _generate_flow(self, start_node, indent="", start_pin=0):
        flow = []
        current = start_node
        current_pin_out = start_pin
        visited = set()
        
        while current and current not in visited:
            visited.add(current)
            next_node = None
            for conn in self.connections:
                na, pa, nb, pb, l1, l2 = conn
                if na == current and pa == current_pin_out:
                    next_node = nb
                    break
            
            if not next_node: break
            current = next_node
            pos_tag = f" -- @Pos({int(current.x)}, {int(current.y)})"
            
            if current.title == "If":
                cond = self._resolve_input_value(current, 1) or "false"
                flow.append(f"{indent}if {cond} then{pos_tag}")
                flow.append(self._generate_flow(current, indent + "    ", 0))
                else_block = self._generate_flow(current, indent + "    ", 1)
                if else_block.strip():
                     flow.append(f"{indent}else")
                     flow.append(else_block)
                flow.append(f"{indent}end")
                break 
            elif current.title == "While":
                cond = self._resolve_input_value(current, 1) or "false"
                flow.append(f"{indent}while {cond} do{pos_tag}")
                flow.append(self._generate_flow(current, indent + "    ", 0))
                flow.append(f"{indent}end")
                remaining = self._generate_flow(current, indent, 1)
                if remaining: flow.append(remaining)
                break 
            elif current.title == "For Pairs":
                table_src = self._resolve_input_value(current, 1) or "{}"
                flow.append(f"{indent}for k, v in ipairs({table_src}) do{pos_tag}")
                
                # We need to map 'Key' and 'Value' usages in the loop body to 'k' and 'v'
                # This requires implicit context support in _resolve_input_value, which is hard.
                # SIMPLIFICATION: We assume connected nodes just use 'k' and 'v' if they are Variables?
                # No, we need output pins.
                
                flow.append(self._generate_flow(current, indent + "    ", 0)) # Loop Pin
                flow.append(f"{indent}end")
                remaining = self._generate_flow(current, indent, 3) # Completed Pin
                if remaining: flow.append(remaining)
                break
            else:
                code = self._node_to_code(current)
                flow.append(indent + code + pos_tag)
                current_pin_out = 0
        return "\n".join(flow)

    def _node_to_code(self, node):
        if node.title == "Print":
            val = self._resolve_input_value(node, 1) or '""'
            return f"print({val})"
        elif node.title == "Set Variable":
            val = self._resolve_input_value(node, 1) or 'nil'
            var_name = node.value or "var"
            return f"{var_name} = {val}"
        elif node.title == "Define Local":
            val = self._resolve_input_value(node, 0) or 'nil'
            var_name = node.value or "var"
            return f"local {var_name} = {val}"
        # Memory API
        if node.title == "WriteInt":
            addr = self._resolve_input_value(node, 1) or "0"
            val = self._resolve_input_value(node, 2) or "0"
            return f"LuaEngine.WriteInt({addr}, {val})"
        if node.title == "WriteFloat":
            addr = self._resolve_input_value(node, 1) or "0"
            val = self._resolve_input_value(node, 2) or "0"
            return f"LuaEngine.WriteFloat({addr}, {val})"
        if node.title == "WriteDouble":
            addr = self._resolve_input_value(node, 1) or "0"
            val = self._resolve_input_value(node, 2) or "0"
            return f"LuaEngine.WriteDouble({addr}, {val})"
        if node.title == "WriteByte":
            addr = self._resolve_input_value(node, 1) or "0"
            val = self._resolve_input_value(node, 2) or "0"
            return f"LuaEngine.WriteByte({addr}, {val})"
        if node.title == "WriteString":
            addr = self._resolve_input_value(node, 1) or "0"
            val = self._resolve_input_value(node, 2) or '""'
            return f"LuaEngine.WriteString({addr}, {val})"
            
        # Drawing API
        if node.title == "DrawText":
            txt = self._resolve_input_value(node, 1) or '""'
            x = self._resolve_input_value(node, 2) or "0"
            y = self._resolve_input_value(node, 3) or "0"
            color = self._resolve_input_value(node, 4) or "0xFFFFFFFF"
            size = self._resolve_input_value(node, 5) or "12"
            return f"LuaEngine.DrawText({txt}, {x}, {y}, {color}, {size})"
            
        if node.title == "DrawRect":
            x = self._resolve_input_value(node, 1) or "0"
            y = self._resolve_input_value(node, 2) or "0"
            w = self._resolve_input_value(node, 3) or "0"
            h = self._resolve_input_value(node, 4) or "0"
            color = self._resolve_input_value(node, 5) or "0xFFFFFFFF"
            filled = self._resolve_input_value(node, 6) or "false"
            if filled.lower() == "true": filled = "true" # Ensure boolean string
            else: filled = "false"
            return f"LuaEngine.DrawRect({x}, {y}, {w}, {h}, {color}, {filled})"
            
        if node.title == "Return":
            val = self._resolve_input_value(node, 1)
            return f"return {val}" if val else "return"
            
        if node.title == "Call":
            func_name = node.value or "MyFunc"
            args = []
            # Gather args from inputs 1..N
            for i in range(1, len(node.inputs)):
                val = self._resolve_input_value(node, i)
                if val: args.append(val)
            arg_str = ", ".join(args)
            return f"{func_name}({arg_str})"
            
        if node.title == "For Pairs":
            # Just return empty, handled in _generate_flow
            return ""

        return f"-- {node.title}"

    def _resolve_input_value(self, node, pin_idx):
        src_node = None
        src_pin = 0
        for conn in self.connections:
            na, pa, nb, pb, l1, l2 = conn
            if nb == node and pb == pin_idx:
                src_node = na
                src_pin = pa
                break
        if not src_node: return None
        
        # Value Handling for Lua Hooks
        if src_node.title == "ReadInt": return f"LuaEngine.ReadInt({self._resolve_input_value(src_node, 0) or 0})"
        if src_node.title == "ReadFloat": return f"LuaEngine.ReadFloat({self._resolve_input_value(src_node, 0) or 0})"
        if src_node.title == "ReadDouble": return f"LuaEngine.ReadDouble({self._resolve_input_value(src_node, 0) or 0})"
        if src_node.title == "ReadByte": return f"LuaEngine.ReadByte({self._resolve_input_value(src_node, 0) or 0})"
        if src_node.title == "ReadString": return f"LuaEngine.ReadString({self._resolve_input_value(src_node, 0) or 0})"
        if src_node.title == "GetScreenWidth": return "LuaEngine.GetScreenWidth()"
        if src_node.title == "GetScreenHeight": return "LuaEngine.GetScreenHeight()"
        
        if src_node.node_type == "Value": return f'"{src_node.value}"' if isinstance(src_node.value, str) and not src_node.value.replace('.', '', 1).isdigit() else str(src_node.value)

        if src_node.title == "Table Literal":
            return src_node.value
            
        if src_node.title == "Get Variable": return src_node.value
        if src_node.title == "Equal":
            a = self._resolve_input_value(src_node, 0) or "0"
            b = self._resolve_input_value(src_node, 1) or "0"
            return f"{a} == {b}"
        if src_node.title == "Add":
             a = self._resolve_input_value(src_node, 0) or "0"
             b = self._resolve_input_value(src_node, 1) or "0"
             return f"{a} + {b}"
        if src_node.title == "Concat":
             a = self._resolve_input_value(src_node, 0) or '""'
             b = self._resolve_input_value(src_node, 1) or '""'
             return f"{a} .. {b}"
        if src_node.title == "Create Table":
             # Collect all inputs
             vals = []
             for i in range(len(src_node.inputs)):
                 v = self._resolve_input_value(src_node, i)
                 if v: vals.append(v)
             return "{" + ", ".join(vals) + "}"
        if src_node.title == "Get Member":
             obj = self._resolve_input_value(src_node, 0) or "nil"
             key = src_node.value or "key"
             return f"{obj}.{key}"
        if src_node.title == "For Pairs":
             # This is tricky without context. 
             # If we are resolving from the For Loop node pins:
             if src_pin == 1: return "k" # Key
             if src_pin == 2: return "v" # Value
             
        if src_node.node_type == "Event":
            if src_pin < len(src_node.outputs): return src_node.outputs[src_pin]
        return None

    def from_lua(self, script):
        self.canvas.delete("all")
        self.nodes = []
        self.connections = []
        self.tag_to_node = {}
        self._init_grid_pattern()
        
        def get_pos(line, default_x, default_y):
            m = re.search(r'-- @Pos\((\d+),\s*(\d+)\)', line)
            if m: return int(m.group(1)), int(m.group(2))
            return default_x, default_y
            
        self.pos_y = 100
        self.pos_x = 350
        lines = [l.rstrip() for l in script.splitlines()] # Keep indentation for structure if needed
        
        # 1. First Pass: Find Functions and Globals
        idx = 0
        gx, gy = 100, 100
        
        # Create OnStart implicitly for Globals?
        # Or parse globals as nodes connected to OnStart?
        on_start = self.add_node("Event: OnStart", [], ["Exec"], "Event", gx, gy)
        
        current_context_node = on_start
        current_pin = 0
        self.scope_params = {}
        
        while idx < len(lines):
            line = lines[idx].strip()
            if not line or (line.startswith("--") and "@Pos" not in line): 
                idx += 1; continue
                
            # Function Definition
            m_func = re.match(r'function\s+(\w+)\s*\(([^)]*)\)\s*\{?', line)
            if m_func:
                name = m_func.group(1)
                args = self._smart_split(m_func.group(2))
                fx, fy = get_pos(line, 100, self.pos_y + 200)
                self.pos_y = fy
                
                # Check if it is an Event
                if name in ["OnFrame", "OnKeyPress", "OnStart"]: # Special names
                     # Note: OnStart usually implicit in blua as Global, but if defined in lua:
                     if name == "OnStart":
                          # Merge with existing?
                          pass
                     else:
                          node_title = f"Event: {name}"
                          # Determine inputs/outputs based on explicit knowledge
                          # OnKeyPress(key) -> Output: Exec, Key
                          outputs = ["Exec"] + args
                          evt = self.add_node(node_title, [], outputs, "Event", fx, fy)
                          self.scope_params = {}
                          for i, arg in enumerate(args): self.scope_params[arg] = (evt, i+1)
                          idx = self._parse_block(lines, idx + 1, evt, 0)
                          continue
                else:
                    # Custom Function Definition
                    outputs = ["Exec"] + args
                    # Use FunctionDef type
                    func_node = self.add_node("Function", [], outputs, "FunctionDef", fx, fy, value=name)
                    self.scope_params = {}
                    for i, arg in enumerate(args): self.scope_params[arg] = (func_node, i+1)
                    idx = self._parse_block(lines, idx + 1, func_node, 0)
                    continue
            
            # Global / Main Scope
            # If not a function, we treat it as Global code (OnStart)
            # Only if we are NOT inside a function. Here we are at root.
            # So parse single line or block
            idx, current_context_node, current_pin = self._parse_line_logic(lines, idx, current_context_node, current_pin, is_global=True)
            
            # Reset scope for globals
            # self.scope_params = {} # Globals are usually literals in this simple parser
            pass

    def _smart_split(self, s):
        # Split by comma, respecting quotes and parentheses/braces
        parts = []
        current = []
        depth_paren = 0
        depth_brace = 0
        in_quote = False
        quote_char = None
        
        for i, c in enumerate(s):
            if in_quote:
                current.append(c)
                if c == quote_char: # Simple check, escaping ignored for brevity
                     in_quote = False
            else:
                if c == '"' or c == "'":
                    in_quote = True
                    quote_char = c
                    current.append(c)
                elif c == '(': depth_paren += 1; current.append(c)
                elif c == ')': depth_paren -= 1; current.append(c)
                elif c == '{': depth_brace += 1; current.append(c)
                elif c == '}': depth_brace -= 1; current.append(c)
                elif c == ',' and depth_paren == 0 and depth_brace == 0:
                    parts.append("".join(current).strip())
                    current = []
                else:
                    current.append(c)
        if current: parts.append("".join(current).strip())
        return parts

    def _parse_block(self, lines, idx, current_node, current_pin):
        while idx < len(lines):
            line = lines[idx].strip()
            if not line or (line.startswith("--") and "@Pos" not in line):
                idx += 1; continue

            if line.startswith("end"): return idx + 1
            if line.startswith("else"): return idx + 1 # Handled by If caller
            
            idx, current_node, current_pin = self._parse_line_logic(lines, idx, current_node, current_pin)
            continue
        return idx

    def _parse_line_logic(self, lines, idx, current_node, current_pin, is_global=False):
        line = lines[idx].strip()
        def get_pos(l, dx, dy):
            m = re.search(r'-- @Pos\((\d+),\s*(\d+)\)', l)
            if m: return int(m.group(1)), int(m.group(2))
            return dx, dy
            
        # 1. Control Flow
        m_print = re.match(r'print\s*\((.*)\)', line)
        if m_print:
            val = m_print.group(1).strip()
            # Remove outer parens if regex captured them (depends on greedy match inside parens)
            # print("hello") -> group 1 is "hello"
            # print(("hello")) -> group 1 is ("hello") - we want to avoid double parens
            if val.startswith("(") and val.endswith(")"): val = val[1:-1]
            
            px, py = get_pos(line, self.pos_x, self.pos_y)
            print_node = self.add_node("Print", ["Exec", "String"], ["Exec"], "Action", px, py)
            if current_node: self.connect(current_node, current_pin, print_node, 0)
            if "-- @Pos" in val: val = val.split("--")[0].strip()
            self._parse_expression(val, print_node, 1)
            current_node = print_node; current_pin = 0; self.pos_x = px + 250
            idx += 1; return idx, current_node, current_pin

        m_if = re.match(r'if\s+(.*)\s+then', line)
        if m_if:
            cond = m_if.group(1)
            ix, iy = get_pos(line, self.pos_x, self.pos_y)
            if_node = self.add_node("If", ["Exec", "Condition"], ["True", "False"], "Flow", ix, iy)
            if current_node: self.connect(current_node, current_pin, if_node, 0)
            self._parse_expression(cond, if_node, 1)
            
            # Parse True Block
            idx = self._parse_block(lines, idx + 1, if_node, 0)
            
            # Check for Else
            if idx < len(lines) and lines[idx-1].strip().startswith("else"):
                idx = self._parse_block(lines, idx, if_node, 1)
            
            # Merge flow back? Visual script doesn't automatically merge flows usually?
            # User has to connect "False" or end of True/False blocks to something.
            # In code -> visual, we break the chain here unless we track where it goes.
            # Simplified: Chain ends here for this branch.
            return idx, None, 0

        # ... (Include While, For loops logic similar to above) ...
        # For Loop (ipairs)
        m_for = re.match(r'for\s+(\w+),\s*(\w+)\s+in\s+ipairs\((.*)\)\s+do', line)
        if m_for:
            k, v, tbl = m_for.groups()
            fx, fy = get_pos(line, self.pos_x, self.pos_y)
            node = self.add_node("For Pairs", ["Exec", "Table"], ["Loop", "Key", "Value", "Completed"], "Flow", fx, fy)
            if current_node: self.connect(current_node, current_pin, node, 0)
            self._parse_expression(tbl, node, 1)
            
            self.scope_params[k] = (node, 1)
            self.scope_params[v] = (node, 2)
            
            idx = self._parse_block(lines, idx+1, node, 0)
            return idx, node, 3 # Continue from Completed
            
        # 2. Assignments & Calls
        # local x = ...
        m_assign = re.match(r'(local\s+)?(\w+)\s*=\s*(.*)', line)
        if m_assign and not line.startswith("if") and not line.startswith("for") and not line.startswith("while"):
             var_name = m_assign.group(2)
             val = m_assign.group(3)
             ax, ay = get_pos(line, self.pos_x, self.pos_y)
             
             # Heuristic: Is it a table definition?
             if val.strip().startswith("{"):
                 if line.startswith("local"):
                      set_node = self.add_node("Define Local", ["Value"], ["Exec"], "Variable", ax, ay, value=var_name)
                 else:
                      set_node = self.add_node("Set Variable", ["Exec", "Value"], ["Exec"], "Variable", ax, ay, value=var_name)
                 
                 # Multiline Table handling
                 if not val.strip().endswith("}"):
                     full_val = val
                     idx += 1
                     while idx < len(lines):
                         l2 = lines[idx]
                         full_val += "\n" + l2
                         if l2.strip() == "}": break # Close at end of line? Roughly..
                         idx += 1
                     val = full_val
                 
                 # Create Table Literal Node (Raw) instead of String Node
                 v_node = self.add_node("Table Literal", [], ["Table"], "Table", ax, ay + 100, value=val) 
                 self.connect(v_node, 0, set_node, 0 if set_node.title == "Define Local" else 1)
             else:
                 if line.startswith("local"):
                      set_node = self.add_node("Define Local", ["Value"], ["Exec"], "Variable", ax, ay, value=var_name)
                      self._parse_expression(val, set_node, 0)
                 else:
                      set_node = self.add_node("Set Variable", ["Exec", "Value"], ["Exec"], "Variable", ax, ay, value=var_name)
                      self._parse_expression(val, set_node, 1)
             
             if current_node: self.connect(current_node, current_pin, set_node, 0)
             self.pos_x = ax + 250
             return idx + 1, set_node, 0
             
        # Function Call: func(args)
        m_call = re.match(r'(\w+(?:\.\w+)?)\((.*)\)', line)
        if m_call:
            func_name = m_call.group(1)
            args_str = m_call.group(2)
            cx, cy = get_pos(line, self.pos_x, self.pos_y)
            
            # Check if built-in (Print, DrawText, etc)
            if func_name == "print":
                 node = self.add_node("Print", ["Exec", "String"], ["Exec"], "Function", cx, cy)
                 self._parse_expression(args_str, node, 1)
            elif func_name == "pyngine.draw_text":
                 node = self.add_node("DrawText", ["Exec", "Text", "X", "Y", "Color", "Size"], ["Exec"], "Action", cx, cy)
                 args = self._smart_split(args_str)
                 for i, a in enumerate(args): self._parse_expression(a, node, i+1)
            # Generic Call
            else:
                 # Call Function Node
                 args = self._smart_split(args_str)
                 inputs = ["Exec"] + [f"Arg{i+1}" for i in range(len(args))]
                 # Use Call type
                 node = self.add_node("Call", inputs, ["Exec", "Result"], "Call", cx, cy, value=func_name)
                 for i, a in enumerate(args): self._parse_expression(a, node, i+1)
            
            if current_node: self.connect(current_node, current_pin, node, 0)
            self.pos_x = cx + 250
            return idx + 1, node, 0
            
        return idx + 1, current_node, current_pin
        
    def _parse_expression(self, expr, target_node, target_pin):
        expr = expr.strip()
        if "--" in expr: expr = expr.split("--")[0].strip()
        if "==" in expr:
            parts = expr.split("==")
            eq_node = self.add_node("Equal", ["A", "B"], ["Result"], "Math", target_node.x - 150, target_node.y + 100)
            self.connect(eq_node, 0, target_node, target_pin)
            self._connect_simple_val(parts[0], eq_node, 0)
            self._connect_simple_val(parts[1], eq_node, 1)
            return
        self._connect_simple_val(expr, target_node, target_pin)

    def _connect_simple_val(self, val, target_node, target_pin):
        val = val.strip()
        if not val: return
        if (val.startswith('"') and val.endswith('"')):
             s_node = self.add_node("String", [], ["Value"], "Value", target_node.x - 150, target_node.y + 50, value=val[1:-1])
             self.connect(s_node, 0, target_node, target_pin); return
        if val.isdigit():
             n_node = self.add_node("Number", [], ["Value"], "Value", target_node.x - 150, target_node.y + 50, value=val)
             self.connect(n_node, 0, target_node, target_pin); return
        if val in self.scope_params:
            evt, pid = self.scope_params[val]
            self.connect(evt, pid, target_node, target_pin)
        else:
            get_node = self.add_node("Get Variable", [], ["Value"], "Variable", target_node.x - 150, target_node.y + 50, value=val)
            self.connect(get_node, 0, target_node, target_pin)
