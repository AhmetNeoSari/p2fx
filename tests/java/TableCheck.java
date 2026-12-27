// Test program (not generated): where a table draws the text of its cells, and whether a
// drawn check box shows its mark. Prints "CELL <text> <centre of the text in its row>" and
// "MARK <selected> <opacity of the unchecked look> <opacity of the checked look>".
import com.example.lab.contract.Backends;
import com.example.lab.frontend.FxNavigator;
import com.example.lab.frontend.Screen;
import com.example.lab.frontend.ViewFactory;
import java.util.Locale;
import javafx.application.Platform;
import javafx.geometry.Bounds;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.control.CheckBox;
import javafx.scene.control.TableCell;
import javafx.scene.control.TableRow;
import javafx.scene.control.TableView;
import javafx.scene.text.Text;
import javafx.stage.Stage;

public final class TableCheck {
    private TableCheck() {
    }

    public static void main(String[] args) {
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
        Stage stage = Fx.call(Stage::new);
        Parent root = Fx.call(() -> {
            FxNavigator nav = new FxNavigator(stage, url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.LAB);
            layout(stage.getScene().getRoot());
            return nav.view(Screen.LAB).root();
        });
        TableView<?> table = (TableView<?>) Fx.call(() -> root.lookup("#zones"));
        Fx.await("rows", 5000, () -> !table.getItems().isEmpty());
        Fx.run(() -> {
            layout(stage.getScene().getRoot());
            for (Node node : table.lookupAll(".table-cell")) {
                TableCell<?, ?> cell = (TableCell<?, ?>) node;
                TableRow<?> row = cell.getTableRow();
                Node text = cell.lookup(".text");
                if (cell.isEmpty() || !(text instanceof Text)) {
                    continue;
                }
                Bounds box = row.sceneToLocal(text.localToScene(text.getBoundsInLocal()));
                System.out.printf(Locale.ROOT, "CELL %s %.1f%n", cell.getText(), box.getCenterY());
            }
            CheckBox box = (CheckBox) root.lookup("#alarm");
            for (boolean selected : new boolean[] {true, false}) {
                box.setSelected(selected);
                layout(stage.getScene().getRoot());
                Parent look = (Parent) box.getGraphic();
                System.out.printf(Locale.ROOT, "MARK %s %.0f %.0f%n", selected,
                        look.getChildrenUnmodifiable().get(0).getOpacity(),
                        look.getChildrenUnmodifiable().get(1).getOpacity());
            }
        });
    }

    private static void layout(Parent root) {
        for (int pass = 0; pass < 3; pass++) {
            root.applyCss();
            root.layout();
        }
    }
}
