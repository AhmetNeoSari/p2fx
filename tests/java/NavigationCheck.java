// Test program (not generated): Stage 8 prototype links in the generated application.
// Usage: NavigationCheck <anchor class of the panel>  (design: tests/penpot_factory.build_navigation)
// Presses buttons and prints one line per step; tests/test_navigation.py checks them:
//   SCREEN <current screen>             DIALOGS <open dialogs, bottom to top>
//   BOX <dialog> x y w h                 where the dialog's frame is in the window
//   ANCHOR <fx:id or class> x y w h      a node's box in the window
//   FOCUS <fx:id ...>                    focus owners after each Tab
//   DIM <dialog> <backdrop colour>       URL <opened url>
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
import javafx.scene.Group;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.control.ButtonBase;
import javafx.scene.input.KeyCode;
import javafx.scene.input.KeyEvent;
import javafx.scene.input.MouseButton;
import javafx.scene.input.MouseEvent;
import javafx.scene.layout.Region;
import javafx.scene.paint.Color;
import javafx.stage.Stage;

public final class NavigationCheck {
    private static FxNavigator nav;
    private static Parent layers;
    private static final List<String> urls = new ArrayList<>();

    private NavigationCheck() {
    }

    public static void main(String[] args) throws Exception {
        try {
            run(args[0]);
        } catch (Throwable e) {
            e.printStackTrace();
            System.exit(1);
        }
        System.exit(0);
    }

    private static void run(String panel) throws Exception {
        Fx.start();
        Fx.run(() -> {
            Stage stage = new Stage();
            nav = new FxNavigator(stage, urls::add);
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.HOME);
            layers = stage.getScene().getRoot();
        });
        resize(480, 360);
        state();
        // manual position below openMenu; Tab stays in the menu; a click outside closes it
        press("openMenu");
        state();
        box(Screen.MENU);
        anchor("#openMenu");
        tab(4);
        clickBackdrop();
        state();
        // the menu follows its anchor when the window grows
        resize(800, 500);
        press("openMenu");
        box(Screen.MENU);
        anchor("#openMenu");
        clickBackdrop();
        resize(480, 360);
        // centred, dimmed, a click outside does not close; apply closes it
        press("filters");
        box(Screen.FILTERS);
        dim(Screen.FILTERS);
        clickBackdrop();
        state();
        press("apply");
        state();
        // toggle at the top right corner of the panel
        press("help");
        box(Screen.TIP);
        anchor("." + panel);
        backdrops();
        press("help");
        state();
        // navigate, back, URL
        press("details");
        state();
        press("back");
        state();
        press("site");
        System.out.println("URL " + String.join(" ", urls));
        // close-overlay without destination; navigate from inside an overlay
        press("openMenu");
        press("close");
        state();
        press("openMenu");
        press("goDetails");
        state();
    }

    private static void resize(double width, double height) throws Exception {
        Fx.run(() -> {
            if (layers.getScene() != null) {
                layers.getScene().setRoot(new Group());
            }
            new Scene(layers, width, height);
            settle();
        });
    }

    private static void settle() {
        for (int pass = 0; pass < 3; pass++) {
            layers.applyCss();
            layers.layout();
        }
    }

    private static void press(String id) throws Exception {
        Fx.run(() -> {
            Node node = find(id);
            Fx.check(node instanceof ButtonBase, "no button #" + id);
            ((ButtonBase) node).fire();
            settle();
        });
    }

    private static Node find(String id) {
        // the top-most match: a dialog's button before the screen's
        List<Node> found = new ArrayList<>(layers.lookupAll("#" + id));
        return found.isEmpty() ? null : found.get(found.size() - 1);
    }

    private static void state() throws Exception {
        String line = Fx.call(() -> {
            List<String> open = new ArrayList<>();
            for (Screen screen : Screen.values()) {
                if (nav.isDialogOpen(screen)) {
                    open.add(screen.name());
                }
            }
            return "SCREEN " + nav.current() + " DIALOGS " + String.join(",", open);
        });
        System.out.println(line);
    }

    private static void box(Screen screen) throws Exception {
        String line = Fx.call(() -> {
            Node frame = nav.frame(screen);
            return "BOX " + screen + " " + bounds(frame);
        });
        System.out.println(line);
    }

    private static void anchor(String selector) throws Exception {
        String line = Fx.call(() -> {
            Node node = layers.lookup(selector);
            Fx.check(node != null, "no node " + selector);
            return "ANCHOR " + selector + " " + bounds(node);
        });
        System.out.println(line);
    }

    private static String bounds(Node node) {
        Bounds b = node.localToScene(node.getLayoutBounds());
        return String.format(Locale.ROOT, "%.1f %.1f %.1f %.1f", b.getMinX(), b.getMinY(), b.getWidth(), b.getHeight());
    }

    private static void dim(Screen screen) throws Exception {
        String line = Fx.call(() -> {
            Region backdrop = topBackdrop();
            Color c = (Color) backdrop.getBackground().getFills().get(0).getFill();
            return String.format(Locale.ROOT, "DIM %s %.0f,%.0f,%.0f,%.2f", screen, c.getRed() * 255,
                    c.getGreen() * 255, c.getBlue() * 255, c.getOpacity());
        });
        System.out.println(line);
    }

    // a dialog that neither dims nor closes on a click outside leaves the screen usable
    private static void backdrops() throws Exception {
        int count = Fx.call(() -> layers.lookupAll(".p2fx-backdrop").size());
        System.out.println("BACKDROPS " + count);
    }

    private static Region topBackdrop() {
        List<Node> found = new ArrayList<>(layers.lookupAll(".p2fx-backdrop"));
        Fx.check(!found.isEmpty(), "no backdrop");
        return (Region) found.get(found.size() - 1);
    }

    private static void clickBackdrop() throws Exception {
        Fx.run(() -> {
            Region backdrop = topBackdrop();
            Event.fireEvent(backdrop, new MouseEvent(MouseEvent.MOUSE_CLICKED, 2, 2, 2, 2, MouseButton.PRIMARY, 1,
                    false, false, false, false, true, false, false, true, false, false, null));
            settle();
        });
    }

    private static void tab(int count) throws Exception {
        String line = Fx.call(() -> {
            List<String> seen = new ArrayList<>();
            Scene scene = layers.getScene();
            seen.add(owner(scene));
            for (int i = 0; i < count; i++) {
                Node target = scene.getFocusOwner();
                Fx.check(target != null, "nothing has the focus");
                target.fireEvent(new KeyEvent(KeyEvent.KEY_PRESSED, "", "", KeyCode.TAB, false, false, false, false));
                seen.add(owner(scene));
            }
            return "FOCUS " + String.join(" ", seen);
        });
        System.out.println(line);
    }

    private static String owner(Scene scene) {
        Node node = scene.getFocusOwner();
        while (node != null && node.getId() == null) {
            node = node.getParent();
        }
        return node == null ? "-" : node.getId();
    }
}
