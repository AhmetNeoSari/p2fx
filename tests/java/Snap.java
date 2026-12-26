// Test program (not generated): loads every screen of a generated app and writes PNG snapshots.
// Usage: Snap <base package> <output folder>
import java.lang.reflect.Method;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Locale;
import java.util.concurrent.Executor;
import java.util.function.Consumer;
import javafx.application.Platform;
import javafx.scene.Parent;
import javafx.stage.Stage;

public final class Snap {
    public static void main(String[] args) throws Exception {
        String base = args[0];
        Path out = Paths.get(args[1]);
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
        Method view = navigatorType.getMethod("view", screenType);
        for (Object screen : screenType.getEnumConstants()) {
            long start = System.nanoTime();
            Object loaded = Fx.call(() -> view.invoke(navigator, screen));
            Parent root = (Parent) loaded.getClass().getMethod("root").invoke(loaded);
            Fx.run(() -> new javafx.scene.Scene(root));
            Fx.snapshot(root, out.resolve(screen.toString().toLowerCase(Locale.ROOT) + ".png"));
            System.out.printf(Locale.ROOT, "%s loaded in %d ms%n", screen, (System.nanoTime() - start) / 1000000);
        }
        Platform.exit();
        System.exit(0);
    }
}
