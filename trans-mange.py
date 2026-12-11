import io
import os
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from google import genai
from dotenv import load_dotenv, set_key
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk
import webbrowser
ENV_FILE = ".env"
load_dotenv(ENV_FILE)
try:
    API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    client = genai.Client(api_key=API_KEY) if API_KEY else genai.Client()
except:
    print("Chưa tải được genai")
#Vietnamese prompt
prompt = "Dịch chữ trong ảnh sang tiếng Việt mượt mà hợp truyện tranh. Chỉ trả về bản dịch."

custom_font_path=""

def get_styled_font(font_size=18, is_bold=False, is_italic=False):
    global custom_font_path
    """Tự động chọn file font tương ứng với Style (Regular, Bold, Italic, Bold-Italic)"""
    if custom_font_path!="":
        return ImageFont.truetype(custom_font_path, font_size)
    	
    font_dir = "c:\\windows\\Fonts\\"
    font_files = ["Arial-Unicode-MS.ttf","Arial.ttf"]
    if is_bold and is_italic:
        font_files = ["Arial-Unicode-Bold-Italic.ttf","Arialbi.ttf"]
    elif is_bold:
        font_files = ["Arial-Unicode-Bold.ttf","Arialbd.ttf"]
    elif is_italic:
        font_files = ["Arial-Unicode-Italic.ttf","Ariali.ttf"]

    for file in font_files:
        for candidate in (os.path.join(font_dir, file), file):
            try:
                return ImageFont.truetype(candidate, font_size)
            except Exception:
                continue

    return ImageFont.load_default()


class MangaTranslatorApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Manga Translator Pro")
        self.image_files = []
        self.current_index = 0
        self.pil_image = None
        self.tk_image = None
        # ---------------------------------------------------------
        # MENU LỰA CHỌN (MENUBAR)
        # ---------------------------------------------------------
        self._build_menu()

        # ---------------------------------------------------------
        # THANH CÔNG CỤ (TOOLBAR) - GIỮ NGUYÊN CÁC CHỨC NĂNG CŨ
        # ---------------------------------------------------------
        panel = tk.Frame(root)
        panel.pack(side=tk.TOP, fill=tk.X, padx=5, pady=5)
        tk.Button(
            panel, text="📁 Select image folder", font=("Tahoma", 11), command=self.load_folder
        ).pack(side=tk.LEFT, padx=5)

        # DROPDOWN CHỌN MODEL
        tk.Label(panel, text=" | 🤖 Model:", font=("Arial", 9, "bold")).pack(
            side=tk.LEFT, padx=2
        )
        self.cb_model = ttk.Combobox(
            panel,
            values=["gemini-flash-lite-latest"],
            state="readonly",
            font=("Tahoma", 11),
            width=25,
        )
        self.cb_model.set("gemini-flash-lite-latest")
        self.cb_model.pack(side=tk.LEFT, padx=2)

        # Nút để tải/làm mới danh sách models từ API
        tk.Button(
            panel,
            text="🔄 Reload Models",
            font=("Tahoma", 11),
            command=self.fetch_models_async,
        ).pack(side=tk.LEFT, padx=2)

        # Nạp danh sách model ngầm ngay khi mở ứng dụng
        self.fetch_models_async()

        # ---------------------------------------------------------
        # CÔNG CỤ CHỌN (RECTANGLE / LASSO)
        # ---------------------------------------------------------
        tk.Label(panel, text=" | Tools:", font=("Arial", 9, "bold")).pack(
            side=tk.LEFT, padx=2
        )
        self.tool_mode = tk.StringVar(value="rect")
        rb_rect = tk.Radiobutton(
            panel,
            text="🔲 Rectangle",
            variable=self.tool_mode,
            font=("Tahoma", 11),
            value="rect",
            indicatoron=0,
            padx=6,
            pady=2,
        )
        rb_rect.pack(side=tk.LEFT, padx=2)

        rb_lasso = tk.Radiobutton(
            panel,
            text="✏️ Lasso",
            variable=self.tool_mode,
            font=("Tahoma", 11),
            value="lasso",
            indicatoron=0,
            padx=6,
            pady=2,
        )
        rb_lasso.pack(side=tk.LEFT, padx=2)

        self.is_blurred = tk.BooleanVar(value=False)

        def on_toggle_blur():
            if self.pil_image is not None:
                self.show_image()

        chk_blur = tk.Checkbutton(
            panel,
            text="🔒 Image blur",
            variable=self.is_blurred,
            font=("Tahoma", 11),
            command=on_toggle_blur,
            indicatoron=0,
            padx=8,
            pady=2,
        )
        chk_blur.pack(side=tk.LEFT, padx=5)

        # NÚT CHUYỂN TRANG
        self.btn_prev = tk.Button(
            panel,
            text="◀ Previous",
            font=("Tahoma", 11),
            command=self.prev_image,
            state=tk.DISABLED,
        )
        self.btn_prev.pack(side=tk.LEFT, padx=(15, 2))
        self.btn_next = tk.Button(
            panel,
            text="Next ▶",
            font=("Tahoma", 11),
            command=self.next_image,
            state=tk.DISABLED,
        )
        self.btn_next.pack(side=tk.LEFT, padx=2)

        self.lbl_info = tk.Label(
            panel,
            font=("Tahoma", 11),
            text="Select tools then drag selection.",
            fg="blue",
        )
        self.lbl_info.pack(side=tk.LEFT, padx=10)

        # Frame chứa Canvas và 2 thanh cuộn
        canvas_frame = tk.Frame(root)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.v_scrollbar = tk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        self.v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.h_scrollbar = tk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        self.h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas = tk.Canvas(
            canvas_frame,
            cursor="cross",
            yscrollcommand=self.v_scrollbar.set,
            xscrollcommand=self.h_scrollbar.set,
        )
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.v_scrollbar.config(command=self.canvas.yview)
        self.h_scrollbar.config(command=self.canvas.xview)

        self.canvas.bind_all(
            "<MouseWheel>",
            lambda e: self.canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"),
        )

        self.autoscroll_active = False
        self.last_event_x = 0
        self.last_event_y = 0
        self.start_x = 0
        self.start_y = 0
        self.points = []

        self.canvas.bind("<ButtonPress-1>", self.on_button_press)
        self.canvas.bind("<B1-Motion>", self.on_move_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_button_release)

    def _build_menu(self):
        menubar = tk.Menu(self.root)

        # Menu chính: Lựa chọn
        selection_menu = tk.Menu(menubar, tearoff=0, font=("Tahoma", 10))
        selection_menu.add_command(
            label="📁 Select image folder", command=self.load_folder
        )

        # Submenu: Cấu hình API Key
        api_menu = tk.Menu(selection_menu, tearoff=0, font=("Tahoma", 10))
        api_menu.add_command(
            label="🔑 Enter API Key", command=self.open_api_key_dialog
        )
        api_menu.add_command(
            label="🔄 Reload models", command=self.fetch_models_async
        )
        api_menu.add_command(
            label="🌐 Get API key", command=self.open_gemini_page
        )

        selection_menu.add_cascade(
            label="⚙️ API Key Config", menu=api_menu
        )
        selection_menu.add_separator()
        selection_menu.add_command(label="☕ Select custom font", command=self.choose_font_file)
        selection_menu.add_command(label="☕ Donate", command=self.open_donate_dialog)
        
        menubar.add_cascade(label="Menu", menu=selection_menu)

        self.root.config(menu=menubar)


    def choose_font_file(self):
	    global custom_font_path
	    font_path = filedialog.askopenfilename(
	        parent=self.root,
	        title="select font",
	        filetypes=[
	            ("Font (.ttf, .otf)", "*.ttf *.otf"),
	            ("TrueType Font (.ttf)", "*.ttf"),
	            ("OpenType Font (.otf)", "*.otf"),
	            ("all", "*.*"),
	        ],
	    )
	    if not font_path:
	        return
	
	    custom_font_path = font_path
	    self.lbl_info.config(text=f"✅ font selected: {os.path.basename(font_path)}")
	    
    def open_api_key_dialog(self):
        """Mở khung nhập API Key, cập nhật client và lưu vào file .env"""
        global API_KEY, client
        current_key = API_KEY or ""
        new_key = simpledialog.askstring(
            "API Key config",
            "Enter your Gemini API Key:",
            initialvalue=current_key,
            show="*",
            parent=self.root,
        )
        if new_key is None:
            return

        cleaned_key = new_key.strip()
        if not cleaned_key:
            messagebox.showwarning(
                " API Key is missing", "API Key must be not empty.", parent=self.root
            )
            return

        API_KEY = cleaned_key
        client = genai.Client(api_key=API_KEY)

        try:
            if not os.path.exists(ENV_FILE):
                with open(ENV_FILE, "w", encoding="utf-8") as f:
                    f.write("")
            set_key(ENV_FILE, "GEMINI_API_KEY", API_KEY)
        except Exception as e:
            print(f"cant save {ENV_FILE}: {e}")

        self.lbl_info.config(text="✅ update api key. Models reloading...")
        self.fetch_models_async()
    def check_api(self):
        if not API_KEY:
            messagebox.showwarning(
                "API Key missing", "Enter API key first.", parent=self.root
            )
            return False
        return True
    def open_gemini_page(self):
        webbrowser.open("https://aistudio.google.com/api-keys")
    def open_donate_dialog(self, auto_open_url=False):
        """Mở cửa sổ Donate và hỗ trợ mở trang web"""
        donate_url = "https://ko-fi.com/Holyeyed"  # Đổi thành link của bạn

        if auto_open_url:
            webbrowser.open(donate_url)

        win = tk.Toplevel(self.root)
        win.title("Ủng hộ tác giả (Donate)")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        width, height = 400, 180
        self.root.update_idletasks()
        x = self.root.winfo_x() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_y() + max(0, (self.root.winfo_height() - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

        frame = tk.Frame(win, padx=16, pady=14)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="☕ Ủng hộ tác giả phát triển công cụ",
            font=("Tahoma", 11, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        tk.Label(
            frame,
            text=f"Link: {donate_url}",
            font=("Tahoma", 9),
            fg="#1a73e8",
        ).pack(anchor="w", pady=(0, 14))

        btn_row = tk.Frame(frame)
        btn_row.pack(fill=tk.X)

        tk.Button(
            btn_row,
            text="🌐 Website",
            font=("Tahoma", 10, "bold"),
            command=lambda: webbrowser.open(donate_url),
        ).pack(side=tk.LEFT) 

        tk.Button(
            btn_row,
            text="Close",
            font=("Tahoma", 10),
            width=10,
            command=win.destroy,
        ).pack(side=tk.RIGHT)

    def fetch_models_async(self):
        """Khởi chạy thread ngầm để gọi models.list() không làm đơ UI"""
        threading.Thread(target=self._async_get_models, daemon=True).start()

    def _async_get_models(self):
        try:
            model_list = []
            for m in client.models.list():
                name = m.name.replace("models/", "")
                if "gemini" in name:
                    model_list.append(name)

            model_list.sort()
            if model_list:
                self.root.after(
                    0, lambda: self._update_model_combobox(model_list)
                )

        except Exception as e:
            print(f"Không thể lấy danh sách models: {e}")

    def _update_model_combobox(self, model_list):
        current_selection = self.cb_model.get()
        self.cb_model["values"] = model_list

        if current_selection in model_list:
            self.cb_model.set(current_selection)
        elif "gemini-flash-lite-latest" in model_list:
            self.cb_model.set("gemini-flash-lite-latest")
        else:
            self.cb_model.set(model_list[0])
        self.lbl_info.config(
            text=f"✅ Đã tải {len(model_list)} model Gemini."
        )

    def load_folder(self):
        if not self.check_api():
            return
        folder = filedialog.askdirectory()
        if not folder:
            return
        valid_exts = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        self.image_files = [
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if f.lower().endswith(valid_exts)
        ]
        self.image_files.sort()
        if self.image_files:
            self.current_index = 0
            self.btn_prev.config(state=tk.NORMAL)
            self.btn_next.config(state=tk.NORMAL)
            self.show_image()

    def show_image(self):
        if not self.image_files:
            return
        path = self.image_files[self.current_index]
        self.lbl_info.config(
            text=f"Page {self.current_index + 1}/{len(self.image_files)}: {os.path.basename(path)}"
        )
        self.pil_image = Image.open(path).convert("RGB")
        display_img = self.pil_image.copy()

        if hasattr(self, "is_blurred") and self.is_blurred.get():
            display_img = display_img.filter(ImageFilter.GaussianBlur(radius=2))

        self.tk_image = ImageTk.PhotoImage(display_img)
        self.canvas.config(
            scrollregion=(0, 0, display_img.width, display_img.height)
        )

        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.tk_image)

    # ---------------------------------------------------------
    # XỬ LÝ SỰ KIỆN KÉO CHUỘT (HỖ TRỢ CẢ RECT LẪN LASSO)
    # ---------------------------------------------------------
    def on_button_press(self, event):
        if self.pil_image is None:
            return
        self.canvas.delete("selection")
        real_x = self.canvas.canvasx(event.x)
        real_y = self.canvas.canvasy(event.y)

        self.start_x = real_x
        self.start_y = real_y

        if self.tool_mode.get() == "lasso":
            self.points = [(real_x, real_y)]

        self.last_event_x = event.x
        self.last_event_y = event.y

        if not self.autoscroll_active:
            self.autoscroll_active = True
            self.auto_scroll_loop()

    def on_move_press(self, event):
        if not self.autoscroll_active:
            return
        self.last_event_x = event.x
        self.last_event_y = event.y
        self.update_selection_draw()

    def auto_scroll_loop(self):
        """Vòng lặp ngầm kiểm tra chuột có sát mép màn hình không để cuộn Canvas"""
        if not self.autoscroll_active:
            return

        margin = 20
        scroll_step = 15

        canv_w = self.canvas.winfo_width()
        canv_h = self.canvas.winfo_height()

        x = self.last_event_x
        y = self.last_event_y

        scrolled = False

        if y < margin:
            self.canvas.yview_scroll(-1 * scroll_step, "units")
            scrolled = True
        elif y > canv_h - margin:
            self.canvas.yview_scroll(scroll_step, "units")
            scrolled = True

        if x < margin:
            self.canvas.xview_scroll(-1 * scroll_step, "units")
            scrolled = True
        elif x > canv_w - margin:
            self.canvas.xview_scroll(scroll_step, "units")
            scrolled = True

        if scrolled:
            self.update_selection_draw()

        self.root.after(30, self.auto_scroll_loop)

    def update_selection_draw(self):
        """Cập nhật nét vẽ Lasso / Rect dựa trên tọa độ thực mới nhất"""
        cur_x = self.canvas.canvasx(self.last_event_x)
        cur_y = self.canvas.canvasy(self.last_event_y)

        if self.tool_mode.get() == "rect":
            self.canvas.delete("selection")
            self.canvas.create_rectangle(
                self.start_x,
                self.start_y,
                cur_x,
                cur_y,
                outline="red",
                width=2,
                tags="selection",
            )
        else:
            if not self.points or (cur_x, cur_y) != self.points[-1]:
                self.points.append((cur_x, cur_y))
                if len(self.points) > 1:
                    self.canvas.create_line(
                        self.points[-2],
                        self.points[-1],
                        fill="red",
                        width=2,
                        tags="selection",
                    )

    def on_button_release(self, event):
        if not self.autoscroll_active:
            return
        self.autoscroll_active = False

        self.last_event_x = event.x
        self.last_event_y = event.y

        end_x = self.canvas.canvasx(event.x)
        end_y = self.canvas.canvasy(event.y)

        if self.tool_mode.get() == "rect":
            x1, x2 = min(self.start_x, end_x), max(self.start_x, end_x)
            y1, y2 = min(self.start_y, end_y), max(self.start_y, end_y)

            if (x2 - x1) < 10 or (y2 - y1) < 10:
                self.canvas.delete("selection")
                return

            points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        else:
            if len(self.points) < 5:
                self.canvas.delete("selection")
                return
            points = list(self.points)

        self.lbl_info.config(text="⏳ Sending request to Gemini...")
        threading.Thread(
            target=self._async_process_crop, args=(points,), daemon=True
        ).start()

    # ---------------------------------------------------------
    # XỬ LÝ BACKGROUND & EDITOR
    # ---------------------------------------------------------
    def _async_process_crop(self, points):
        selected_model = self.cb_model.get()

        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)

        cropped_img = self.pil_image.crop((x1, y1, x2, y2))


        try:
            response = client.models.generate_content(
                model=selected_model, contents=[prompt, cropped_img]
            )
            raw_text = (response.text or "").strip()
        except Exception as e:
            err_msg = str(e)
            if "503" in err_msg or "UNAVAILABLE" in err_msg:
                self.root.after(
                    0,
                    lambda: messagebox.showwarning(
                        "Server Busy (503)",
                        f"Model '{selected_model}' overload.\nSelect another model!",
                    ),
                )
            else:
                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Error API", f"Detail: {err_msg}"
                    ),
                )

            self.root.after(0, self.show_image)
            return

        self.root.after(
            0, lambda: self.open_custom_editor(raw_text, points, x1, y1, x2, y2)
        )

    def wrap_text_by_pixels(self, text, font, max_w):
        """Chia dòng chính xác dựa trên chiều rộng pixel thực tế của từng từ"""
        lines = []
        for paragraph in text.split("\n"):
            words = paragraph.split(" ")
            if not words or words == [""]:
                lines.append("")
                continue

            current_line = []
            for word in words:
                test_line = (
                    " ".join(current_line + [word]) if current_line else word
                )
                bbox = font.getbbox(test_line)
                line_w = bbox[2] - bbox[0]

                if line_w <= max_w:
                    current_line.append(word)
                else:
                    if current_line:
                        lines.append(" ".join(current_line))
                        current_line = [word]
                    else:
                        lines.append(word)
            if current_line:
                lines.append(" ".join(current_line))
        return lines

    def _render_rotated_text_onto_image(
        self,
        target_rgb_img,
        text,
        font,
        box_w,
        box_h,
        center_base_x,
        center_base_y,
        x_shift,
        y_shift,
        angle,
    ):
        """Vẽ đoạn text đã ngắt dòng và xoay theo góc `angle` (độ) lên ảnh đích"""
        if not text or box_w <= 0 or box_h <= 0:
            return

        lines = self.wrap_text_by_pixels(text, font, box_w)
        if not lines:
            return

        line_height = font.getbbox("A")[3] + 2
        pad_layer = 20
        max_line_w = max(
            (font.getbbox(line)[2] - font.getbbox(line)[0]) for line in lines
        )
        layer_w = max(1, int(max_line_w) + pad_layer * 2)
        layer_h = max(1, int(len(lines) * line_height) + pad_layer * 2)

        text_layer = Image.new("RGBA", (layer_w, layer_h), (0, 0, 0, 0))
        layer_draw = ImageDraw.Draw(text_layer)

        cur_y = pad_layer
        for line in lines:
            bbox = font.getbbox(line)
            line_w = bbox[2] - bbox[0]
            line_x = (layer_w - line_w) // 2
            layer_draw.text(
                (line_x, cur_y), line, fill=(0, 0, 0, 255), font=font
            )
            cur_y += line_height

        # Vị trí tâm mong muốn của khối chữ trên ảnh
        dest_cx = center_base_x + x_shift
        dest_cy = center_base_y + y_shift

        if angle != 0:
            rotated_layer = text_layer.rotate(
                angle,
                resample=Image.Resampling.BICUBIC,
                expand=True,
            )
        else:
            rotated_layer = text_layer

        paste_x = int(dest_cx - rotated_layer.width / 2)
        paste_y = int(dest_cy - rotated_layer.height / 2)

        rgba_target = target_rgb_img.convert("RGBA")
        rgba_target.alpha_composite(rotated_layer, dest=(paste_x, paste_y))
        target_rgb_img.paste(rgba_target.convert("RGB"), (0, 0))

    # --- POPUP BIÊN TẬP KÈM KHUNG XEM TRƯỚC (PREVIEW) ---
    def open_custom_editor(self, initial_text, points, x1, y1, x2, y2):
        top = tk.Toplevel(self.root)
        top.title("Editor and preview")

        window_width = 900
        window_height = 580
        self.root.update_idletasks()
        rx, ry = self.root.winfo_x(), self.root.winfo_y()
        rw, rh = self.root.winfo_width(), self.root.winfo_height()
        cx = rx + max(0, (rw - window_width) // 2)
        cy = ry + max(0, (rh - window_height) // 2)
        top.geometry(f"{window_width}x{window_height}+{cx}+{cy}")
        top.transient(self.root)
        top.grab_set()

        left_frame = tk.Frame(top, width=420)
        left_frame.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10
        )

        right_frame = tk.LabelFrame(
            top, text="🔍 preview", font=("Arial", 10, "bold")
        )
        right_frame.pack(
            side=tk.RIGHT, fill=tk.BOTH, expand=False, padx=10, pady=10
        )

        tk.Label(
            left_frame, text="Text:", font=("Arial", 10, "bold")
        ).pack(anchor="w")

        txt_box = tk.Text(left_frame, wrap=tk.WORD, font=("Arial", 11), height=5)
        txt_box.pack(fill=tk.BOTH, expand=True, pady=(2, 5))
        txt_box.insert("1.0", initial_text)

        # ---------------------------------------------------------
        # KHU VỰC ĐỊNH DẠNG FONT (SIZE, BOLD, ITALIC)
        # ---------------------------------------------------------
        style_frame = tk.LabelFrame(
            left_frame, text=" Format Font", font=("Arial", 9, "bold")
        )
        style_frame.pack(fill=tk.X, pady=2, ipadx=5, ipady=2)

        self.var_bold = tk.BooleanVar(value=False)
        self.var_italic = tk.BooleanVar(value=False)

        chk_bold = tk.Checkbutton(
            style_frame,
            text="B (Bold)",
            variable=self.var_bold,
            font=("Arial", 9, "bold"),
        )
        chk_bold.pack(side=tk.LEFT, padx=2)

        chk_italic = tk.Checkbutton(
            style_frame,
            text="I (Italic)",
            variable=self.var_italic,
            font=("Arial", 9, "italic"),
        )
        chk_italic.pack(side=tk.LEFT, padx=2)

        font_scale = tk.Scale(
            style_frame,
            from_=8,
            to=40,
            orient=tk.HORIZONTAL,
            label="Font size:",
        )
        font_scale.set(16)
        font_scale.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=5)

        # ---------------------------------------------------------
        # KHU VỰC VỊ TRÍ, GÓC QUAY & ĐỘ MỜ VIỀN
        # ---------------------------------------------------------
        pos_frame = tk.LabelFrame(
            left_frame,
            text=" 🎯 Positon, rotate, edge",
            font=("Arial", 9, "bold"),
        )
        pos_frame.pack(fill=tk.X, pady=5, ipadx=5, ipady=2)

        y_offset_scale = tk.Scale(
            pos_frame,
            from_=-50,
            to=50,
            orient=tk.HORIZONTAL,
            label="Adjust (Up ⬆️ | Down ⬇️):",
        )
        y_offset_scale.set(0)
        y_offset_scale.pack(fill=tk.X, expand=True, padx=5)

        x_offset_scale = tk.Scale(
            pos_frame,
            from_=-50,
            to=50,
            orient=tk.HORIZONTAL,
            label="Adjust (Left ⬅️ | Right ➡ ):",
        )
        x_offset_scale.set(0)
        x_offset_scale.pack(fill=tk.X, expand=True, padx=5)

        # Thanh quay text (-45 độ đến +45 độ)
        rotate_scale = tk.Scale(
            pos_frame,
            from_=-45,
            to=45,
            orient=tk.HORIZONTAL,
            label="Rotate (Degee 🔄):",
        )
        rotate_scale.set(0)
        rotate_scale.pack(fill=tk.X, expand=True, padx=5)

        blur_offset_scale = tk.Scale(
            pos_frame,
            from_=0,
            to=20,
            orient=tk.HORIZONTAL,
            label="Edge Blur(Feather / Blur):",
        )
        blur_offset_scale.set(3)
        blur_offset_scale.pack(fill=tk.X, expand=True, padx=5)

        # --- PREVIEW CANVAS ---
        crop_w, crop_h = (x2 - x1), (y2 - y1)
        pad_x = int(crop_w * 0.2)
        pad_y = int(crop_h * 0.2)

        preview_crop = self.pil_image.crop(
            (x1 - pad_x, y1 - pad_y, x2 + pad_x, y2 + pad_y)
        )
        preview_w, preview_h = preview_crop.size

        preview_canvas = tk.Canvas(
            right_frame,
            width=preview_w,
            height=preview_h,
            bg="gray",
            highlightthickness=1,
            highlightbackground="#ccc",
        )
        preview_canvas.pack(padx=10, pady=10)

        self.preview_tk_img = None

        def update_preview(*args):
            text = txt_box.get("1.0", tk.END).strip()
            current_size = font_scale.get()
            is_b = self.var_bold.get()
            is_i = self.var_italic.get()
            y_shift = y_offset_scale.get()
            x_shift = x_offset_scale.get()
            angle = rotate_scale.get()
            blur_radius = blur_offset_scale.get()

            img_copy = preview_crop.copy()

            rel_points = [
                (px - x1 + pad_x, py - y1 + pad_y) for px, py in points
            ]

            mask = Image.new("L", (preview_w, preview_h), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.polygon(rel_points, fill=255)

            if blur_radius > 0:
                mask = mask.filter(ImageFilter.GaussianBlur(radius=blur_radius))

            white_bg = Image.new("RGB", (preview_w, preview_h), (255, 255, 255))
            img_copy = Image.composite(white_bg, img_copy, mask)

            font = get_styled_font(
                font_size=current_size, is_bold=is_b, is_italic=is_i
            )
            box_w, box_h = crop_w - 8, crop_h - 8
            center_base_x = pad_x + 4 + box_w / 2
            center_base_y = pad_y + 4 + box_h / 2

            self._render_rotated_text_onto_image(
                target_rgb_img=img_copy,
                text=text,
                font=font,
                box_w=box_w,
                box_h=box_h,
                center_base_x=center_base_x,
                center_base_y=center_base_y,
                x_shift=x_shift,
                y_shift=y_shift,
                angle=angle,
            )

            self.preview_tk_img = ImageTk.PhotoImage(img_copy)
            preview_canvas.config(width=preview_w, height=preview_h)
            preview_canvas.create_image(
                0, 0, anchor=tk.NW, image=self.preview_tk_img
            )

        def save_and_close():
            user_text = txt_box.get("1.0", tk.END).strip()
            chosen_size = font_scale.get()
            is_b = self.var_bold.get()
            is_i = self.var_italic.get()
            y_shift = y_offset_scale.get()
            x_shift = x_offset_scale.get()
            angle = rotate_scale.get()
            blur_radius = blur_offset_scale.get()

            top.destroy()
            if user_text:
                self.draw_mask_and_text_custom(
                    user_text,
                    chosen_size,
                    is_b,
                    is_i,
                    y_shift,
                    x_shift,
                    angle,
                    blur_radius,
                    points,
                    x1,
                    y1,
                    x2,
                    y2,
                )
            else:
                self.show_image()

        txt_box.bind("<KeyRelease>", update_preview)
        font_scale.config(command=update_preview)
        chk_bold.config(command=update_preview)
        chk_italic.config(command=update_preview)
        y_offset_scale.config(command=update_preview)
        x_offset_scale.config(command=update_preview)
        rotate_scale.config(command=update_preview)
        blur_offset_scale.config(command=update_preview)
        update_preview()

        btn_frame = tk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, pady=5)

        tk.Button(
            btn_frame,
            text="✅ Finish and insert",
            bg="#4CAF50",
            fg="white",
            font=("Arial", 10, "bold"),
            command=save_and_close,
        ).pack(side=tk.RIGHT, padx=5)
        tk.Button(
            btn_frame,
            text="❌ Cancel",
            command=lambda: (top.destroy(), self.show_image()),
        ).pack(side=tk.RIGHT)

    # ---------------------------------------------------------
    # HÀM VẼ CHỮ LÊN ẢNH GỐC CÓ TÍNH VỊ TRÍ & GÓC QUAY
    # ---------------------------------------------------------
    def draw_mask_and_text_custom(
        self,
        text,
        font_size,
        is_bold,
        is_italic,
        y_shift,
        x_shift,
        angle,
        blur_radius,
        points,
        x1,
        y1,
        x2,
        y2,
    ):
        current_filepath = self.image_files[self.current_index]

        # 1. Tự động sao lưu ảnh gốc
        folder_dir, filename = os.path.split(current_filepath)
        backup_dir = os.path.join(folder_dir, "_backups")
        if not os.path.exists(backup_dir):
            os.makedirs(backup_dir)
        backup_filepath = os.path.join(backup_dir, filename)
        if not os.path.exists(backup_filepath):
            shutil.copy2(current_filepath, backup_filepath)

        # 2. XÓA NỀN BẰNG MASK MỜ RÌA
        w, h = self.pil_image.size

        mask = Image.new("L", (w, h), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.polygon(points, fill=255)

        if blur_radius > 0:
            mask = mask.filter(ImageFilter.GaussianBlur(radius=blur_radius))

        white_overlay = Image.new("RGB", (w, h), (255, 255, 255))
        self.pil_image = Image.composite(white_overlay, self.pil_image, mask)

        # 3. CHÈN CHỮ TIẾNG VIỆT (HỖ TRỢ QUAY)
        box_w = x2 - x1 - 8
        box_h = y2 - y1 - 8

        if box_w > 0 and box_h > 0:
            font = get_styled_font(
                font_size=font_size, is_bold=is_bold, is_italic=is_italic
            )
            center_base_x = x1 + 4 + box_w / 2
            center_base_y = y1 + 4 + box_h / 2

            self._render_rotated_text_onto_image(
                target_rgb_img=self.pil_image,
                text=text,
                font=font,
                box_w=box_w,
                box_h=box_h,
                center_base_x=center_base_x,
                center_base_y=center_base_y,
                x_shift=x_shift,
                y_shift=y_shift,
                angle=angle,
            )

        # 4. LƯU VÀ CẬP NHẬT GIAO DIỆN
        ext = os.path.splitext(current_filepath)[1].lower()
        if ext in [".jpg", ".jpeg"]:
            self.pil_image.save(current_filepath, quality=100, subsampling=0)
        else:
            self.pil_image.save(current_filepath)

        self.show_image()
        self.lbl_info.config(
            text="✅ Insert completed!"
        )

    def prev_image(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.show_image()

    def next_image(self):
        if self.current_index < len(self.image_files) - 1:
            self.current_index += 1
            self.show_image()


if __name__ == "__main__":
    root = tk.Tk()
    app = MangaTranslatorApp(root)
    root.mainloop()