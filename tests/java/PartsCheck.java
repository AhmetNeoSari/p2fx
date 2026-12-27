// Test program (not generated): Stage 8 include parts (fx:include) in the generated application.
// Usage: PartsCheck  (design: tests/penpot_factory.build_parts)
// Prints "SCREEN <current>", "BAR <screen> x y w h" (the part's root in the window) and
// "COMPACT <screen> <selected>" (the part's toggle, whose ViewModel the screens share).
import com.example.parts.contract.Backends;
import com.example.parts.frontend.FxNavigator;
import com.example.parts.frontend.Screen;
import com.example.parts.frontend.ViewFactory;
import java.util.Locale;
import javafx.application.Platform;
import javafx.geometry.Bounds;
import javafx.scene.Group;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.control.ButtonBase;
import javafx.scene.control.ToggleButton;
import javafx.stage.Stage;

public final class PartsCheck {
    private static FxNavigator nav;
    private static Parent layers;

    private PartsCheck() {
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
            Stage stage = new Stage();
            nav = new FxNavigator(stage, url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.HOME);
            layers = stage.getScene().getRoot();
            layers.getScene().setRoot(new Group());
            new Scene(layers, 420, 400);
            settle();
        });
        report();
        Fx.run(() -> ((ToggleButton) layers.lookup("#compact")).setSelected(true));
        report();
        press("toSettings");
        report();
        press("toHome");
        report();
    }

    private static void settle() {
        for (int pass = 0; pass < 3; pass++) {
            layers.applyCss();
            layers.layout();
        }
    }

    private static void press(String id) throws Exception {
        Fx.run(() -> {
            Node node = layers.lookup("#" + id);
            Fx.check(node instanceof ButtonBase, "no button #" + id);
            ((ButtonBase) node).fire();
            settle();
        });
    }

    private static void report() throws Exception {
        String lines = Fx.call(() -> {
            Node compact = layers.lookup("#compact");
            Fx.check(compact != null, "the part is not in the screen");
            Node bar = compact.getParent();
            while (bar.getParent() != null && !bar.getStyleClass().contains("p2fx-part")) {
                bar = bar.getParent();
            }
            Bounds b = bar.localToScene(bar.getLayoutBounds());
            return "SCREEN " + nav.current() + "\n"
                    + String.format(Locale.ROOT, "BAR %s %.1f %.1f %.1f %.1f%n", nav.current(), b.getMinX(),
                            b.getMinY(), b.getWidth(), b.getHeight())
                    + "COMPACT " + nav.current() + " " + ((ToggleButton) compact).isSelected();
        });
        System.out.println(lines);
    }
}
