// Test program (not generated): Stage 7 keyboard navigation and control states.
// Usage: ControlsCheck keys            -> "ORDER id id ..." (Tab from the first control) and
//                                         "BACK id" (Shift+Tab from the first control)
//        ControlsCheck states id:pseudo ... -> one "STATE id:pseudo bg=.. text=.. opacity=.. border=.."
//                                         line each, with only that pseudo-class turned on
import com.example.controls.contract.Backends;
import com.example.controls.frontend.FxNavigator;
import com.example.controls.frontend.Screen;
import com.example.controls.frontend.ViewFactory;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import javafx.application.Platform;
import javafx.css.PseudoClass;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.control.Labeled;
import javafx.scene.input.KeyCode;
import javafx.scene.input.KeyEvent;
import javafx.scene.layout.Background;
import javafx.scene.layout.Border;
import javafx.scene.layout.BorderStroke;
import javafx.scene.layout.Region;
import javafx.scene.paint.Color;
import javafx.scene.paint.Paint;
import javafx.stage.Stage;

public final class ControlsCheck {
    private ControlsCheck() {
    }

    public static void main(String[] args) throws Exception {
        try {
            run(args);
        } catch (Throwable e) {
            e.printStackTrace();
            System.exit(1);
        }
        System.exit(0);
    }

    private static void run(String[] args) throws Exception {
        Fx.start();
        Stage stage = Fx.call(Stage::new);
        Parent root = Fx.call(() -> {
            FxNavigator nav = new FxNavigator(stage, url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.CONTROLS);
            // the scroll pane puts the screen into the scene when its skin is made
            stage.getScene().getRoot().applyCss();
            stage.getScene().getRoot().layout();
            return nav.view(Screen.CONTROLS).root();
        });
        Scene scene = Fx.call(root::getScene);
        Fx.check(scene != null, "the screen must be in a scene");
        if (args[0].equals("keys")) {
            Node first = Fx.call(() -> root.lookup("#name"));
            Fx.run(first::requestFocus);
            List<String> order = new ArrayList<>();
            for (int i = 0; i < 40; i++) {
                String id = Fx.call(() -> owner(scene));
                if (!order.isEmpty() && id.equals(order.get(0))) {
                    break;
                }
                order.add(id);
                Fx.run(() -> press(scene, false));
            }
            System.out.println("ORDER " + String.join(" ", order));
            Fx.run(first::requestFocus);
            Fx.run(() -> press(scene, true));
            System.out.println("BACK " + Fx.call(() -> owner(scene)));
            return;
        }
        for (int i = 1; i < args.length; i++) {
            String[] target = args[i].split(":");
            Node node = Fx.call(() -> root.lookup("#" + target[0]));
            Fx.check(node != null, "no control #" + target[0]);
            PseudoClass pseudo = PseudoClass.getPseudoClass(target[1]);
            String line = Fx.call(() -> {
                // only this pseudo-class: the generated bindings may have turned on a state
                for (PseudoClass on : new ArrayList<>(node.getPseudoClassStates())) {
                    node.pseudoClassStateChanged(on, false);
                }
                node.pseudoClassStateChanged(pseudo, true);
                root.applyCss();
                String result = describe(node);
                node.pseudoClassStateChanged(pseudo, false);
                return result;
            });
            System.out.println("STATE " + args[i] + " " + line);
        }
    }

    // the control that has the focus (an inner editor reports its control)
    private static String owner(Scene scene) {
        Node node = scene.getFocusOwner();
        while (node != null && node.getId() == null) {
            node = node.getParent();
        }
        return node == null ? "-" : node.getId();
    }

    private static void press(Scene scene, boolean shift) {
        Node target = scene.getFocusOwner();
        Fx.check(target != null, "nothing has the focus");
        target.fireEvent(new KeyEvent(KeyEvent.KEY_PRESSED, "", "", KeyCode.TAB, shift, false, false, false));
    }

    private static String describe(Node node) {
        String bg = "-";
        String border = "-";
        if (node instanceof Region) {
            Background background = ((Region) node).getBackground();
            if (background != null && !background.getFills().isEmpty()) {
                bg = hex(background.getFills().get(0).getFill());
            }
            Border b = ((Region) node).getBorder();
            if (b != null) {
                List<String> colors = new ArrayList<>();
                for (BorderStroke stroke : b.getStrokes()) {
                    colors.add(hex(stroke.getTopStroke()));
                }
                border = String.join(",", colors);
            }
        }
        String text = node instanceof Labeled ? hex(((Labeled) node).getTextFill()) : "-";
        return String.format(Locale.ROOT, "bg=%s text=%s opacity=%.2f border=%s", bg, text, node.getOpacity(), border);
    }

    private static String hex(Paint paint) {
        if (!(paint instanceof Color)) {
            return String.valueOf(paint);
        }
        Color c = (Color) paint;
        if (c.getOpacity() == 0) {
            return "transparent";
        }
        return String.format(Locale.ROOT, "#%02x%02x%02x", Math.round(c.getRed() * 255),
                Math.round(c.getGreen() * 255), Math.round(c.getBlue() * 255));
    }
}
