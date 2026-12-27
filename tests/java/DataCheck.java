// Test program (not generated): Stage 9 data in the generated application.
// Usage: DataCheck <snapshot.png> [states|live]   (design: tests/penpot_factory.build_data)
// "live" (p2fx.yaml: alerts update: live): the mock changes the list rows; a ListFeed applies
// a burst of changes from another thread in order, in few UI hand-overs.
// "states": prints the placeholders while loading and after it (run with
// -Dapp.mock.empty=load or -Dapp.mock.fail=load), then reloads without the failure.
// Opens the Orders screen with the mock backend, waits for the load and prints:
//   LOADING <true|false>                 whether the load is still running
//   TABLE <rows> | <column titles>       ROW <cells of one row, | between>
//   LIST <items> | <texts of each drawn row, / between rows>
//   COMBO <id> <items, | between> = <selected>
//   PLACEHOLDER <id> <text>              what an empty / loading / failed list shows
//   REQUEST <selected mode> <selected city>   after choosing in the combos
import com.example.data.contract.Backends;
import com.example.data.contract.ListChange;
import com.example.data.frontend.ListFeed;
import com.example.data.frontend.Scheduler;
import com.example.data.frontend.FxNavigator;
import com.example.data.frontend.Screen;
import com.example.data.frontend.ViewFactory;
import com.example.data.frontend.orders.OrdersViewModel;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicInteger;
import javafx.application.Platform;
import javafx.collections.FXCollections;
import javafx.collections.ListChangeListener;
import javafx.collections.ObservableList;
import javafx.scene.Node;
import javafx.scene.Parent;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Label;
import javafx.scene.control.ListCell;
import javafx.scene.control.ListView;
import javafx.scene.control.TableColumn;
import javafx.scene.control.TableView;
import javafx.stage.Stage;

public final class DataCheck {
    private static FxNavigator nav;
    private static Parent root;

    private DataCheck() {
    }

    public static void main(String[] args) throws Exception {
        try {
            if (args.length > 1 && args[1].equals("states")) {
                states(args[0]);
            } else if (args.length > 1 && args[1].equals("live")) {
                live();
            } else {
                run(args[0]);
            }
        } catch (Throwable e) {
            e.printStackTrace();
            System.exit(1);
        }
        System.exit(0);
    }

    private static void run(String snapshot) throws Exception {
        Fx.start();
        Stage stage = Fx.call(Stage::new);
        root = Fx.call(() -> {
            nav = new FxNavigator(stage, url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.ORDERS);
            stage.getScene().getRoot().applyCss();
            stage.getScene().getRoot().layout();
            return stage.getScene().getRoot();
        });
        OrdersViewModel vm = Fx.call(() -> (OrdersViewModel) nav.view(Screen.ORDERS).viewModel());
        System.out.println("LOADING " + Fx.call(() -> vm.loadRunningProperty().get()));
        Fx.await("load", 5000, () -> !vm.loadRunningProperty().get());
        settle();
        table();
        list();
        combo("mode");
        combo("city");
        Fx.snapshot(root, Paths.get(snapshot));
        Fx.run(() -> {
            @SuppressWarnings("unchecked")
            ComboBox<String> mode = (ComboBox<String>) root.lookup("#mode");
            mode.getSelectionModel().select("Manuel");
            @SuppressWarnings("unchecked")
            ComboBox<String> city = (ComboBox<String>) root.lookup("#city");
            city.getSelectionModel().select(0);
        });
        System.out.println("REQUEST " + Fx.call(() -> vm.modeSelectionProperty().get() + " "
                + vm.citySelectionProperty().get()));
        // the view model's selection drives the table
        Fx.run(() -> vm.ordersSelectionProperty().set(vm.getOrders().get(1)));
        System.out.println("SELECTED " + Fx.call(() -> ((TableView<?>) root.lookup("#orders"))
                .getSelectionModel().getSelectedIndex()));
    }

    private static OrdersViewModel open() throws Exception {
        Fx.start();
        Stage stage = Fx.call(Stage::new);
        root = Fx.call(() -> {
            nav = new FxNavigator(stage, url -> { });
            nav.attach(new ViewFactory(Backends.fromSystemProperty(), nav, Platform::runLater));
            nav.start(Screen.ORDERS);
            stage.getScene().getRoot().applyCss();
            stage.getScene().getRoot().layout();
            return stage.getScene().getRoot();
        });
        return Fx.call(() -> (OrdersViewModel) nav.view(Screen.ORDERS).viewModel());
    }

    private static void states(String snapshot) throws Exception {
        OrdersViewModel vm = open();
        settle();
        placeholder("orders");
        placeholder("alerts");
        Fx.await("load", 5000, () -> !vm.loadRunningProperty().get());
        settle();
        placeholder("orders");
        placeholder("alerts");
        System.out.println("ERROR " + Fx.call(() -> vm.errorMessageProperty().get()));
        Fx.snapshot(root, Paths.get(snapshot));
        System.clearProperty("app.mock.fail");
        System.clearProperty("app.mock.empty");
        Fx.run(vm::reload);
        Fx.await("reload", 5000, () -> !vm.loadRunningProperty().get());
        settle();
        System.out.println("RELOADED " + Fx.call(() -> vm.getOrders().size() + " " + vm.getAlerts().size()
                + " error=" + vm.loadErrorProperty().get().isEmpty()));
    }

    private static void live() throws Exception {
        OrdersViewModel vm = open();
        Fx.await("load", 5000, () -> !vm.loadRunningProperty().get());
        AtomicInteger changes = new AtomicInteger();
        Fx.run(() -> vm.getAlerts().addListener((ListChangeListener<Object>) c -> changes.incrementAndGet()));
        Thread.sleep(1500);
        int count = changes.get();
        System.out.println("LIVE changed=" + (count > 2) + " rate=" + (count <= 20)
                + " size=" + Fx.call(() -> vm.getAlerts().size()));

        ObservableList<String> rows = FXCollections.observableArrayList();
        AtomicInteger handOvers = new AtomicInteger();
        Executor ui = task -> {
            handOvers.incrementAndGet();
            Platform.runLater(task);
        };
        ListFeed<String> feed = new ListFeed<>(ui, Scheduler.system(), 30, rows);
        Thread pusher = new Thread(() -> {
            feed.offer(ListChange.replaceAll(Arrays.asList("a", "b")));
            for (int i = 0; i < 1000; i++) {
                feed.offer(ListChange.add("r" + i));
            }
            feed.offer(ListChange.remove(0));
            feed.offer(ListChange.set(0, "B"));
            feed.offer(ListChange.add(1, "x"));
            feed.offer(ListChange.remove(5000));
        });
        pusher.start();
        pusher.join();
        Thread.sleep(300);
        System.out.println("FEED " + Fx.call(() -> rows.size() + " " + rows.subList(0, 3) + " " + rows.get(rows.size() - 1))
                + " handovers=" + (handOvers.get() <= 3));
    }

    private static void placeholder(String id) throws Exception {
        String line = Fx.call(() -> {
            Node node = root.lookup("#" + id);
            Node holder = node instanceof TableView ? ((TableView<?>) node).getPlaceholder()
                    : ((ListView<?>) node).getPlaceholder();
            Label label = (Label) holder;
            String pseudo = label.getPseudoClassStates().toString();
            return "PLACEHOLDER " + id + " " + label.getText() + " " + pseudo + " shown=" + (label.getScene() != null);
        });
        System.out.println(line);
    }

    private static void settle() throws Exception {
        Fx.run(() -> {
            for (int i = 0; i < 3; i++) {
                root.applyCss();
                root.layout();
            }
        });
    }

    private static void table() throws Exception {
        List<String> lines = Fx.call(() -> {
            TableView<?> table = (TableView<?>) root.lookup("#orders");
            List<String> out = new ArrayList<>();
            List<String> titles = new ArrayList<>();
            for (TableColumn<?, ?> column : table.getColumns()) {
                titles.add(column.getText());
            }
            out.add("TABLE " + table.getItems().size() + " | " + String.join(" | ", titles));
            for (int row = 0; row < table.getItems().size(); row++) {
                List<String> cells = new ArrayList<>();
                for (TableColumn<?, ?> column : table.getColumns()) {
                    Object value = column.getCellData(row);
                    cells.add(value == null ? "" : value.toString());
                }
                out.add("ROW " + String.join(" | ", cells));
            }
            return out;
        });
        lines.forEach(System.out::println);
    }

    private static void list() throws Exception {
        String line = Fx.call(() -> {
            ListView<?> list = (ListView<?>) root.lookup("#alerts");
            List<String> rows = new ArrayList<>();
            for (Node cell : list.lookupAll(".list-cell")) {
                ListCell<?> listCell = (ListCell<?>) cell;
                if (listCell.isEmpty() || listCell.getGraphic() == null) {
                    continue;
                }
                List<String> texts = new ArrayList<>();
                for (Node label : listCell.getGraphic().lookupAll(".label")) {
                    texts.add(((Label) label).getText());
                }
                rows.add(listCell.getIndex() + ":" + String.join(",", texts));
            }
            rows.sort(null);
            return "LIST " + list.getItems().size() + " | " + String.join(" / ", rows);
        });
        System.out.println(line);
    }

    private static void combo(String id) throws Exception {
        String line = Fx.call(() -> {
            ComboBox<?> combo = (ComboBox<?>) root.lookup("#" + id);
            List<String> items = new ArrayList<>();
            for (Object item : combo.getItems()) {
                items.add(String.valueOf(item));
            }
            return "COMBO " + id + " " + String.join("|", items) + " = " + combo.getValue();
        });
        System.out.println(line);
    }
}
