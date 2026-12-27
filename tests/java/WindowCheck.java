// Test program (not generated): dialogs in a window of their own (p2fx.yaml window:).
// Design: tests/penpot_factory.build_navigation with Filters `window: modal` and Tip
// `window: modeless`. The navigator gets a window shower that records the window instead of
// showing it: no window appears on the desktop. Prints one line per step:
//   SCREEN <current> DIALOGS <open dialogs> OVERLAYS <dialogs over the screen>
//   WINDOW <dialog> <title> <modality> owner|none <w>x<h>   a window was shown
//   HIDDEN <dialog>                       a window was hidden
//   ACTIVE <dialog> true|false            whether the dialog's ViewModel is active
//   BOX <fx:id> x y w h                   a node's box in its window
import com.example.nav.contract.Backends;
import com.example.nav.frontend.FxNavigator;
import com.example.nav.frontend.Screen;
import com.example.nav.frontend.ViewFactory;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import javafx.application.Platform;
import javafx.event.Event;
import javafx.geometry.Bounds;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.control.ButtonBase;
import javafx.stage.Stage;
import javafx.stage.WindowEvent;

public final class WindowCheck {
    private static FxNavigator nav;
    private static Stage main;
    private static Parent layers;
    private static final List<Stage> shown = new ArrayList<>();

    private WindowCheck() {
    }

    public static void main(String[] args) throws Exception {
        try {
            run();
        } catch (Throwable e) {
            e.printStackTrace();
            System.exit(1);
        }
        System.exit(0);
    }

    private static void run() throws Exception {
        Fx.start();
        Fx.run(() -> {
            main = new Stage();
            nav = new FxNavigator(main, url -> { }, WindowCheck::show);
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.HOME);
            layers = main.getScene().getRoot();
        });
        state();
        press(layers, "filters");
        state();
        active(Screen.FILTERS);
        box(Screen.FILTERS, "apply");
        press(window(Screen.FILTERS), "apply");
        state();
        active(Screen.FILTERS);
        press(layers, "help");
        state();
        press(layers, "help");
        state();
        press(layers, "help");
        press(layers, "filters");
        Fx.run(() -> nav.goTo(Screen.DETAILS));
        state();
        // the user closes the window
        Fx.run(() -> {
            Stage tip = stage(Screen.TIP);
            Event.fireEvent(tip, new WindowEvent(tip, WindowEvent.WINDOW_HIDDEN));
        });
        state();
        Fx.run(() -> nav.goTo(Screen.HOME));
        press(layers, "openMenu");
        state();
    }

    private static void show(Stage window) {
        shown.add(window);
        Screen screen = screenOf(window);
        System.out.println(String.format(Locale.ROOT, "WINDOW %s %s %s %s %.0fx%.0f", screen, window.getTitle(),
                window.getModality(), window.getOwner() == main ? "owner" : "none",
                window.getScene().getWidth(), window.getScene().getHeight()));
    }

    private static Screen screenOf(Stage window) {
        for (Screen screen : Screen.values()) {
            if (window.getScene().getRoot() == nav.frame(screen)) {
                return screen;
            }
        }
        throw new AssertionError("window of no screen");
    }

    private static Stage stage(Screen screen) {
        for (Stage window : shown) {
            if (screenOf(window) == screen) {
                return window;
            }
        }
        throw new AssertionError("no window for " + screen);
    }

    private static Parent window(Screen screen) throws Exception {
        return Fx.call(() -> stage(screen).getScene().getRoot());
    }

    // dialogs open at the last step: a window dialog that closed since prints HIDDEN
    private static final List<Screen> open = new ArrayList<>();

    private static void state() throws Exception {
        String line = Fx.call(() -> {
            StringBuilder hidden = new StringBuilder();
            List<String> names = new ArrayList<>();
            int overlays = 0;
            for (Screen screen : Screen.values()) {
                boolean isOpen = nav.isDialogOpen(screen);
                if (isOpen) {
                    names.add(screen.name());
                    if (screen.window() == Screen.Window.NONE) {
                        overlays++;
                    }
                }
                if (open.contains(screen) && !isOpen && screen.window() != Screen.Window.NONE) {
                    hidden.append("HIDDEN ").append(screen).append('\n');
                }
                open.remove(screen);
                if (isOpen) {
                    open.add(screen);
                }
            }
            return hidden + "SCREEN " + nav.current() + " DIALOGS " + String.join(",", names)
                    + " OVERLAYS " + overlays;
        });
        System.out.println(line);
    }

    private static void active(Screen screen) throws Exception {
        boolean value = Fx.call(() -> nav.view(screen).viewModel().isActive());
        System.out.println("ACTIVE " + screen + " " + value);
    }

    private static void press(Parent root, String id) throws Exception {
        Fx.run(() -> {
            // a scroll pane's content enters the scene with its skin
            root.applyCss();
            root.layout();
            List<Node> found = new ArrayList<>(root.lookupAll("#" + id));
            Fx.check(!found.isEmpty() && found.get(found.size() - 1) instanceof ButtonBase, "no button #" + id);
            ((ButtonBase) found.get(found.size() - 1)).fire();
            root.applyCss();
            root.layout();
        });
    }

    private static void box(Screen screen, String id) throws Exception {
        String line = Fx.call(() -> {
            Parent root = stage(screen).getScene().getRoot();
            root.applyCss();
            root.layout();
            Node node = root.lookup("#" + id);
            Fx.check(node != null, "no #" + id);
            Bounds b = node.localToScene(node.getLayoutBounds());
            return String.format(Locale.ROOT, "BOX %s %.1f %.1f %.1f %.1f", id, b.getMinX(), b.getMinY(),
                    b.getWidth(), b.getHeight());
        });
        System.out.println(line);
    }
}
