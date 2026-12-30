/*
 * Компактное нативное окно WebKit2GTK для встроенной ГИС-карты
 * «Красная книга Республики Беларусь» на Linux.
 *
 * Управление через stdin (построчно):
 *   URL <url>   — загрузить или обновить URL карты
 *   SHOW        — показать и активировать окно
 *   HIDE        — скрыть окно без перезагрузки страницы
 *   QUIT / EOF  — корректно завершить процесс
 *
 * Аргументы:
 *   argv[1] — начальный URL (обязательно)
 *   argv[2] — путь к PNG-иконке окна (опционально)
 */

#include <gtk/gtk.h>
#include <webkit2/webkit2.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    GtkWidget *window;
    WebKitWebView *webview;
    gchar *current_url;
} AppState;

static gboolean on_delete_event(GtkWidget *widget, GdkEvent *event, gpointer user_data) {
    (void)event;
    (void)user_data;
    gtk_widget_hide(widget);
    return TRUE; /* сохраняем окно «тёплым» для мгновенного повторного открытия */
}

static void handle_command(AppState *state, const gchar *line) {
    if (line == NULL) {
        return;
    }
    if (g_str_has_prefix(line, "URL ")) {
        const gchar *url = line + 4;
        if (url[0] != '\0' && (state->current_url == NULL || strcmp(state->current_url, url) != 0)) {
            g_free(state->current_url);
            state->current_url = g_strdup(url);
            webkit_web_view_load_uri(state->webview, state->current_url);
        }
    } else if (strcmp(line, "SHOW") == 0) {
        gtk_widget_show_all(state->window);
        gtk_window_present(GTK_WINDOW(state->window));
    } else if (strcmp(line, "HIDE") == 0) {
        gtk_widget_hide(state->window);
    } else if (strcmp(line, "QUIT") == 0) {
        gtk_main_quit();
    }
}

static gboolean on_stdin_ready(GIOChannel *source, GIOCondition condition, gpointer user_data) {
    AppState *state = (AppState *)user_data;

    if (condition & (G_IO_HUP | G_IO_ERR | G_IO_NVAL)) {
        gtk_main_quit();
        return FALSE;
    }

    gchar *line = NULL;
    gsize len = 0;
    GError *error = NULL;
    GIOStatus status = g_io_channel_read_line(source, &line, &len, NULL, &error);

    if (status == G_IO_STATUS_NORMAL && line != NULL) {
        g_strchomp(line);
        handle_command(state, line);
        g_free(line);
        return TRUE;
    }

    if (error != NULL) {
        g_error_free(error);
    }
    if (status == G_IO_STATUS_EOF || status == G_IO_STATUS_ERROR) {
        gtk_main_quit();
        return FALSE;
    }
    return TRUE;
}

int main(int argc, char **argv) {
    if (argc < 2 || argv[1][0] == '\0') {
        fprintf(stderr, "Usage: %s <url> [icon.png]\n", argv[0]);
        return 1;
    }

    gtk_init(&argc, &argv);

    AppState state;
    memset(&state, 0, sizeof(state));
    state.current_url = g_strdup(argv[1]);

    state.window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(state.window), "Красная книга Беларуси — ГИС-карта");
    gtk_window_set_default_size(GTK_WINDOW(state.window), 1120, 740);
    gtk_window_set_position(GTK_WINDOW(state.window), GTK_WIN_POS_CENTER);

    if (argc >= 3 && argv[2][0] != '\0' && g_file_test(argv[2], G_FILE_TEST_IS_REGULAR)) {
        gtk_window_set_icon_from_file(GTK_WINDOW(state.window), argv[2], NULL);
    }

    g_signal_connect(state.window, "delete-event", G_CALLBACK(on_delete_event), &state);

    WebKitSettings *settings = webkit_settings_new();
    webkit_settings_set_enable_javascript(settings, TRUE);
    webkit_settings_set_enable_html5_local_storage(settings, TRUE);
    webkit_settings_set_hardware_acceleration_policy(
        settings, WEBKIT_HARDWARE_ACCELERATION_POLICY_ON_DEMAND
    );

    state.webview = WEBKIT_WEB_VIEW(webkit_web_view_new_with_settings(settings));
    g_object_unref(settings);

    gtk_container_add(GTK_CONTAINER(state.window), GTK_WIDGET(state.webview));
    webkit_web_view_load_uri(state.webview, state.current_url);
    gtk_widget_show_all(state.window);

    GIOChannel *stdin_channel = g_io_channel_unix_new(fileno(stdin));
    g_io_channel_set_encoding(stdin_channel, NULL, NULL);
    g_io_channel_set_buffered(stdin_channel, TRUE);
    g_io_add_watch(
        stdin_channel,
        G_IO_IN | G_IO_HUP | G_IO_ERR | G_IO_NVAL,
        on_stdin_ready,
        &state
    );
    g_io_channel_unref(stdin_channel);

    gtk_main();

    g_free(state.current_url);
    return 0;
}
