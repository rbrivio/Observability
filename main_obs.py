import sys
import numpy as np
import matplotlib
matplotlib.use("Qt5Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from PyQt5.QtCore import Qt, QDate, QRegExp
from PyQt5.QtWidgets import (
    QApplication, QWidget, QMainWindow, QPushButton, QVBoxLayout, QHBoxLayout, QDateEdit, QFormLayout, QLineEdit,
    QDialog, QFileDialog, QComboBox, QTextEdit, QMessageBox, QAction, QGridLayout, QLabel, QDoubleSpinBox)
from PyQt5.QtGui import QFont, QIcon, QRegExpValidator, QKeySequence, QColor, QPalette
import astropy.units as u
from astroplan import AtNightConstraint, AltitudeConstraint, MoonSeparationConstraint, AirmassConstraint, MoonIlluminationConstraint
import funcs_obs as fo
from fc_funcs import create_fc
import warnings
warnings.filterwarnings("ignore")

def apply_theme(app: QApplication):
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, Qt.white)
    pal.setColor(QPalette.WindowText, QColor(30, 34, 45))
    pal.setColor(QPalette.Base, Qt.white)
    pal.setColor(QPalette.Text, QColor(20, 23, 31))
    pal.setColor(QPalette.Button, Qt.white)
    pal.setColor(QPalette.ButtonText, QColor(45, 50, 65)) 
    app.setPalette(pal)

def apply_dark_theme(app: QApplication):
    app.setStyle("Fusion")
    pal = QPalette()
    for role, c in {
        QPalette.ColorRole.Window: "#1b1c21", QPalette.ColorRole.WindowText: "#e8e9ee",
        QPalette.ColorRole.Base: "#1b1c21", QPalette.ColorRole.AlternateBase: "#202127",
        QPalette.ColorRole.Text: "#e8e9ee", QPalette.ColorRole.Button: "#2f313b",
        QPalette.ColorRole.ButtonText: "#e8e9ee", QPalette.ColorRole.Highlight: "#4f8cff",
        QPalette.ColorRole.HighlightedText: "#ffffff", QPalette.ColorRole.ToolTipBase: "#23242b",
        QPalette.ColorRole.ToolTipText: "#e8e9ee",
    }.items():
        pal.setColor(role, QColor(c))
    app.setPalette(pal)


def apply_mpl_light_theme():
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#333333",
        "axes.labelcolor": "#222222",
        "text.color": "#222222",
        "xtick.color": "#333333",
        "ytick.color": "#333333",
        "grid.color": "#cccccc",
        "savefig.facecolor": "white",
    })


def apply_mpl_dark_theme():
    plt.rcParams.update({
        "figure.facecolor": "#1b1c21",
        "axes.facecolor": "#1b1c21",
        "axes.edgecolor": "#e8e9ee",
        "axes.labelcolor": "#e8e9ee",
        "text.color": "#e8e9ee",
        "xtick.color": "#e8e9ee",
        "ytick.color": "#e8e9ee",
        "grid.color": "#444650",
        "savefig.facecolor": "#1b1c21",
    })

class PopupWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Convert coordinates")
        self.resize(200,50)

        layout = QVBoxLayout()

        # Initial parameters
        layout.addWidget(QLabel("Insert coordinates (comma separated):"))
        self.params_edit = QLineEdit()
        layout.addWidget(self.params_edit)

        # OK / Cancel buttons
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("OK")
        cancel_btn = QPushButton("Cancel")
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)
        self.setLayout(layout)

        # Connections
        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

    def get_values(self):
        input_params = self.params_edit.text()
        try:
            coord = [str(x.strip()) for x in input_params.split(",")]
            if len(coord) != 2:
                raise ValueError("Expected two coordinates")
            print(coord)
            _, newra, newdec = fo.coords_conv(coord[0], coord[1])
            print(newra, newdec)
            return newra, newdec
        except ValueError:
            return None, None
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        central = QWidget()
        self.setCentralWidget(central)
        self.setWindowTitle("Observability")
        self.resize(1200, 600)
        self.setMinimumSize(900, 550)

        # Main layout
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        # Data
        self.text_ra = QLineEdit()
        self.text_dec = QLineEdit()
        self.text_date = QDateEdit()
        self.text_date.setCalendarPopup(True)
        self.text_date.setDisplayFormat("yyyy-MM-dd")
        self.text_date.setDate(QDate.currentDate())
        self.text_site = QComboBox()
        self.text_site.addItems(["La Silla", "Paranal", "La Palma", "Mt. Graham", "Asiago", "Cerro Tololo", "Mauna Kea", "Cerro Pachon", "MeerKAT", "San Pedro Martir", "Xinglong"])

        # Constraints
        self.max_airmass = QDoubleSpinBox()
        self.max_airmass.setRange(1.0, 5.0)
        self.max_airmass.setSingleStep(0.1)
        self.max_airmass.setValue(2.9)

        self.min_md = QDoubleSpinBox()
        self.min_md.setRange(0, 180)
        self.min_md.setSingleStep(1)
        self.min_md.setSuffix(" °")
        self.min_md.setValue(30)

        self.max_li = QDoubleSpinBox()
        self.max_li.setRange(0, 1)
        self.max_li.setSingleStep(0.05)
        self.max_li.setValue(1.0)

        for w in (self.text_ra, self.text_dec):
            w.setFixedWidth(100)
        for w in (self.text_site, self.text_date):
            w.setFixedWidth(130)
        for w in (self.max_airmass, self.min_md, self.max_li):
            w.setFixedWidth(80)
            w.setKeyboardTracking(True)

        regex = QRegExp(r"[+-]?\d{1,2}:\d{2}:\d{2}(\.\d+)?")
        self.text_ra.setValidator(QRegExpValidator(regex))
        self.text_dec.setValidator(QRegExpValidator(regex))

        # Buttons
        self.btn_file = QPushButton("Select file for multiple objects")
        self.style_button(self.btn_file, "#3498db", size=[220, 50])
        self.btn_file.clicked.connect(self.open_file)

        self.btn_plot = QPushButton("Plot observability")
        self.style_button(self.btn_plot, "orange", size=[240, 50],fontsize=20)
        self.btn_plot.clicked.connect(self.generate_plot)
        self.btn_plot.setDefault(True)
        self.btn_plot.setShortcut("Ctrl+Return")

        self.btn_clear = QPushButton("Clear")
        self.style_button(self.btn_clear, "#e14c3c", size=[80,30],fontsize=12, border_px=1)
        self.btn_clear.clicked.connect(self.clear_imports)

        # Plot area
        self.figure, self.ax = plt.subplots()
        self.ax.axis('off')
        self.canvas = FigureCanvas(self.figure)
        
        # Layouts
        left_layout = QHBoxLayout()
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        grid.setColumnMinimumWidth(2, 24)
        grid.setColumnMinimumWidth(5, 24)
        self._add_in_grid(0, 0, "RA:", self.text_ra, grid);    self._add_in_grid(0, 3, "Site:", self.text_site, grid);    self._add_in_grid(0, 6, "Max airmass:", self.max_airmass, grid)
        self._add_in_grid(1, 0, "Dec:", self.text_dec, grid);  self._add_in_grid(1, 3, "Date:", self.text_date, grid);    self._add_in_grid(1, 6, "Min moon distance:", self.min_md, grid)
        self._add_in_grid(2, 6, "Max lunar illumination:", self.max_li, grid)
        grid.setColumnStretch(9, 1)
        self.text_ra.setPlaceholderText("hh:mm:ss")
        self.text_dec.setPlaceholderText("dd:mm:ss")
        self.min_md.setToolTip("[deg]")
        self.max_li.setToolTip("0 (new) to 1 (full)")
        left_layout.addLayout(grid)

        right_layout = QVBoxLayout()
        #right_layout.addWidget(self.btn_file)
        right_layout.addWidget(self.btn_plot, alignment=Qt.AlignRight | Qt.AlignVCenter)
        right_layout.addWidget(self.btn_clear, alignment=Qt.AlignRight | Qt.AlignVCenter)

        upper_layout = QHBoxLayout()
        upper_layout.setSpacing(24)
        upper_layout.addStretch()
        upper_layout.addLayout(left_layout)
        upper_layout.addLayout(right_layout)
        upper_layout.addStretch()
        layout.addLayout(upper_layout, 2)
        layout.addWidget(self.canvas, 8)

        QWidget.setTabOrder(self.text_ra, self.text_dec)
        QWidget.setTabOrder(self.text_dec, self.text_site)
        QWidget.setTabOrder(self.text_site, self.text_date)
        QWidget.setTabOrder(self.text_date, self.max_airmass)
        QWidget.setTabOrder(self.max_airmass, self.min_md)
        QWidget.setTabOrder(self.min_md, self.max_li)
        QWidget.setTabOrder(self.max_li, self.btn_plot)
        QWidget.setTabOrder(self.btn_plot, self.btn_clear)

        # Variables
        self.selected_file = None
        self.target_names = []
        self._build_menu_and_shortcuts()
        self.dark_mode = False

    def _build_menu_and_shortcuts(self):
        m = self.menuBar().addMenu("File")
        for text, key, slot in (
            ("Load file", "Ctrl+O", self.open_file),
            ("Save plot", "Ctrl+S", self.save_plot),
        ):
            a = QAction(text, self)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(slot)
            m.addAction(a)

        m2 = self.menuBar().addMenu("Extra")
        a20 = QAction("Convert coordinates", self)
        a20.triggered.connect(self.convert_coords)
        m2.addAction(a20)
        a21 = QAction("Create finding chart", self)
        a21.triggered.connect(self.query_fc)
        m2.addAction(a21)
        

        m3 = self.menuBar().addMenu("Settings")
        self.theme_action = QAction("Dark theme", self)
        self.theme_action.setCheckable(True)
        self.theme_action.setChecked(False)
        self.theme_action.triggered.connect(self.toggle_theme)
        m3.addAction(self.theme_action)

    def toggle_theme(self):
        app = QApplication.instance()
        
        self.dark_mode = not self.dark_mode
        if self.dark_mode:
            apply_dark_theme(app)
            apply_mpl_dark_theme()
            self.theme_action.setText("Light theme")
        else:
            apply_theme(app)
            apply_mpl_light_theme()
            self.theme_action.setText("Dark theme")
        #self.theme_action.setChecked(self.dark_mode)

        for canvas in self.findChildren(FigureCanvas):
            fig = canvas.figure

            fig.set_facecolor(plt.rcParams["figure.facecolor"])

            for ax in fig.axes:
                ax.set_facecolor(plt.rcParams["axes.facecolor"])

                ax.tick_params(colors=plt.rcParams["xtick.color"])
                ax.xaxis.label.set_color(plt.rcParams["axes.labelcolor"])
                ax.yaxis.label.set_color(plt.rcParams["axes.labelcolor"])
                ax.title.set_color(plt.rcParams["text.color"])

                for spine in ax.spines.values():
                    spine.set_color(plt.rcParams["axes.edgecolor"])

                ax.grid(
                    visible=True,
                    color=plt.rcParams["grid.color"]
                )

            canvas.draw_idle()

    def style_button(self, button, color, size=[210, 50],fontsize=14, border_px=2):
        button.setFixedSize(size[0], size[1])
        button.setFont(QFont("Verdana", fontsize)) #, QFont.Bold
        button.setStyleSheet(f"""
            QPushButton {{
                background-color: {color};
                color: white;
                border-radius: 12px;
                border: {int(border_px)}px solid dark{color[1:]};
            }}
            QPushButton:hover {{
                background-color: dark{color[1:]};
            }}
            QPushButton:pressed {{
                background-color: black;
            }}
        """)

    def style_textedit(self, textedit):
        textedit.setStyleSheet("""
            QTextEdit {
                background-color: #f5f5f5;
                border: 1px solid #D0D7DE;
                border-radius: 6px;
            }
        """)

    def convert_coords(self):
        conv_dialog = PopupWindow(self)
        if conv_dialog.exec_() != QDialog.Accepted:
                return
        newra, newdec = conv_dialog.get_values()
        if newra is None:
            QMessageBox.warning(self, "Error", "Invalid coordinates")
            return
        try:
            QMessageBox.information(self, "Converted coordinates", f"RA: {float(newra):.2f}\nDec: {float(newdec):.2f}")
        except:
            QMessageBox.information(self, "Converted coordinates", f"RA: {newra}\nDec: {newdec}")


    def _add_in_grid(self, row, col, text, widget, grid):
        lbl = QLabel(text)
        grid.addWidget(lbl, row, col, alignment=Qt.AlignRight | Qt.AlignVCenter)
        grid.addWidget(widget, row, col + 1)

    def open_file(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "Choose data file", "", "Data Files (*.csv *.txt *.dat);;All Files (*)")
        if file_name:
            self.selected_file = file_name
            print(f"Selected file: {file_name}")
        else:
            return
    
    def save_plot(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save plot", "observability.png", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if not path:
            return
        self.ax.figure.savefig(path, dpi=300, bbox_inches='tight')

    def clear_imports(self):
        self.selected_file = None

    def on_pick(self, event):
        print("Pick:", event.artist.get_label())
        #event.artist.set_visible(False)
        picked_line = event.artist
        gid = picked_line.get_gid()
        if not gid:
            return

        if event.mouseevent is getattr(self, '_last_mouse_event', None):
            return
        self._last_mouse_event = event.mouseevent
        group = self.moon_degs.get(gid, [])
        if not group:
            return

        # Hide/show toggle on every lines with the same gid
        new_visible = not group[0].get_visible()
        for art in group:
            art.set_visible(new_visible)

        for md in self.moon_degs.get(gid, []):
            md.set_visible(new_visible)

        legend = self.ax.get_legend()
        if legend:
            handles = getattr(legend, 'legend_handles', None) or getattr(legend, 'legendHandles', [])
            for leg_line, leg_text in zip(handles, legend.get_texts()):
                if leg_text.get_text() == gid:
                    leg_line.set_alpha(1.0 if new_visible else 0.2)

        self.canvas.draw_idle()


    def generate_plot(self):

        self.figure.clf()
        self.ax = self.figure.add_subplot(111)

        if hasattr(self, 'cid_pick'):
            self.figure.canvas.mpl_disconnect(self.cid_pick)

        if self.selected_file:
            try:
                self.target_names, ra, dec = np.genfromtxt(self.selected_file,unpack=True, dtype=str)
                if len(ra) == 0 or len(dec) == 0 or len(ra) != len(dec):
                    QMessageBox.warning(self, "Invalid selection", f"Invalid RA, Dec provided!")
                    return
            except:
                QMessageBox.warning(self, "Invalid selection", f"Invalid data in file. Please check...")
                self.ax.axis('off')
                return

            if self.text_ra.text().strip() != '' and self.text_dec.text().strip() != '':
                ra = np.append(ra, self.text_ra.text().strip())
                dec = np.append(dec, self.text_dec.text().strip())
                self.target_names = np.append(self.target_names,'User target')

        else:
            ra = [self.text_ra.text().strip()]
            dec = [self.text_dec.text().strip()]
            self.target_names = ['Target']
            if ra==[''] or dec==['']:
                QMessageBox.warning(self, "Invalid selection", f"Invalid RA, Dec provided!")
                return

        site = self.text_site.currentText()
        date_str = self.text_date.date().toString("yyyy-MM-dd")

        try:
            constraints = [AtNightConstraint.twilight_astronomical(), AltitudeConstraint(min=20*u.deg), 
                        MoonSeparationConstraint(min=float(self.min_md.value())*u.deg), 
                        AirmassConstraint(max=float(self.max_airmass.value()), min=1.0024, boolean_constraint=True),
                        MoonIlluminationConstraint(max=float(self.max_li.value()))]

            self.moon_degs = fo.plot_observability(self.ax,site,ra,dec, date=date_str,target_names=self.target_names, constraints=constraints, dark=self.dark_mode)
            self.cid_pick = self.canvas.mpl_connect("pick_event", self.on_pick)

            legend = self.ax.get_legend()
            if legend:
                handles = getattr(legend, 'legend_handles', None) or getattr(legend, 'legendHandles', [])
                for leg_line, leg_text in zip(handles, legend.get_texts()):
                    leg_line.set_picker(5)
                    leg_line.set_gid(leg_text.get_text())

        except Exception as e:
            QMessageBox.warning(self,"Exception", f"Error in plotting: {e}")
            return

        self.canvas.draw_idle()

    def query_fc(self):
        if self.text_ra.text().strip() != '' and self.text_dec.text().strip() != '':
            ra = self.text_ra.text().strip()
            dec = self.text_dec.text().strip()
            output = create_fc(ra, dec, size=5, filt='r', errorbox=5)
            if output != 'Success':
                QMessageBox.warning(self,"Invalid query", f"{output}")
            
        else:
            QMessageBox.warning(self,"Invalid coordinates", f"Please provde valid RA/Dec values!")
            return



if __name__ == "__main__":
    app = QApplication(sys.argv)
    apply_theme(app)
    app.setWindowIcon(QIcon("assets/obs_logo.png"))
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())
