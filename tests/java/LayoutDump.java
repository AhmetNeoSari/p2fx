// Test program (not generated): lays a screen out at a window size and prints node bounds.
// Usage: LayoutDump <base package> <SCREEN_CONSTANT> <width> <height> [<width> <height> ...]
// Output per size: "size W H", then "node <style class> x y w h" in scene coordinates for every
// node whose style class starts with "s-" (one per Penpot shape) or that has an fx:id.
// The screen sits in the navigator's scroll pane, as in the real window. With -Dsnap=<folder>
// a PNG per size is written as well.
import java.lang.reflect.Method;
import java.nio.file.Paths;
import java.util.Locale;
import java.util.concurrent.Executor;
import java.util.function.Consumer;
import javafx.application.Platform;
import javafx.geometry.Bounds;
import javafx.scene.Group;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.Scene;
import javafx.scene.image.WritableImage;
import javafx.stage.Stage;

public final class LayoutDump {
    public static void main(String[] args) {
        try {
            run(args);
        } catch (Throwable failure) {
            failure.printStackTrace();
            System.exit(1);
        }
        System.exit(0);
    }

    private static void run(String[] args) throws Exception {
        String base = args[0];
        Fx.start();
        Class<?> screenType = Class.forName(base + ".frontend.Screen");
        Class<?> navigatorType = Class.forName(base + ".frontend.FxNavigator");
        Class<?> factoryType = Class.forName(base + ".frontend.ViewFactory");
        Class<?> backendType = Class.forName(base + ".contract.Backend");
        Object backend = Class.forName(base + ".contract.Backends").getMethod("fromSystemProperty").invoke(null);
        Object navigator = Fx.call(() -> {
            Object nav = navigatorType.getConstructor(Stage.class, Consumer.class)
                    .newInstance(new Stage(), (Consumer<String>) url -> { });
            Object factory = factoryType.getConstructor(backendType, Class.forName(base + ".frontend.Navigator"),
                    Executor.class).newInstance(backend, nav, (Executor) Platform::runLater);
            navigatorType.getMethod("attach", factoryType).invoke(nav, factory);
            return nav;
        });
        Object screen = screenType.getMethod("valueOf", String.class).invoke(null, args[1]);
        Method frame = navigatorType.getMethod("frame", screenType);
        Parent window = (Parent) Fx.call(() -> frame.invoke(navigator, screen));
        StringBuilder out = new StringBuilder();
        String snap = System.getProperty("snap");
        for (int i = 2; i + 1 < args.length; i += 2) {
            double width = Double.parseDouble(args[i]);
            double height = Double.parseDouble(args[i + 1]);
            WritableImage image = Fx.call(() -> {
                // a scene of the window's size, as a stage of that size would have
                if (window.getScene() != null) {
                    window.getScene().setRoot(new Group());
                }
                new Scene(window, width, height);
                for (int pass = 0; pass < 3; pass++) {
                    window.applyCss();
                    window.layout();
                }
                out.append("size ").append(fmt(width)).append(' ').append(fmt(height)).append('\n');
                dump(window, out);
                return snap == null ? null : window.snapshot(null, null);
            });
            if (image != null) {
                Fx.writePng(image,
                        Paths.get(snap, args[1].toLowerCase(Locale.ROOT) + "-" + args[i] + "x" + args[i + 1] + ".png"));
            }
        }
        System.out.print(out);
        Platform.exit();
    }

    private static String fmt(double value) {
        return String.format(Locale.ROOT, "%.2f", value);
    }

    private static void dump(Node node, StringBuilder out) {
        if (!node.isVisible()) {
            return;
        }
        String key = node.getId();
        for (String cls : node.getStyleClass()) {
            if (cls.startsWith("s-")) {
                key = cls;
            }
        }
        if (key != null) {
            Bounds b = node.localToScene(node.getLayoutBounds());
            out.append("node ").append(key).append(' ').append(fmt(b.getMinX())).append(' ')
                    .append(fmt(b.getMinY())).append(' ').append(fmt(b.getWidth())).append(' ')
                    .append(fmt(b.getHeight()));
            if (node.isResizable()) {
                out.append(' ').append(fmt(node.minWidth(-1))).append(' ').append(fmt(node.prefWidth(-1)))
                        .append(' ').append(fmt(node.minHeight(-1))).append(' ')
                        .append(fmt(node.prefHeight(-1)));
            }
            out.append(' ').append(node.getClass().getSimpleName()).append('\n');
        }
        if (node instanceof Parent) {
            for (Node child : ((Parent) node).getChildrenUnmodifiable()) {
                dump(child, out);
            }
        }
    }
}
