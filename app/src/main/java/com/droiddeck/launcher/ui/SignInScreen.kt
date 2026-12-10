package com.droiddeck.launcher.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.width
import androidx.compose.material3.HorizontalDivider
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.droiddeck.launcher.session.RossSignIn

private val Ink = Color(0xFFE8EEF6)
private val Muted = Color(0xFF9FB0C6)
private val Accent = Color(0xFF4C8DFF)
private val Field = Color(0xFF15233A)
private val Problem = Color(0xFFFF8A80)
private val Line = Color(0xFF2A3B57)

/**
 * RossDesk: the sign-in screen shown before the Linux desktop starts - the user's name, the password if one is set,
 * and KDE Plasma, LXQt, MATE, Xfce, Cinnamon or IceWM. It fills the screen, like a desktop's login screen. [onSignIn] runs once the choices are
 * saved; [onSettings] shows DroidDeck's own screen (its settings); Back ([onBack]) leaves for Android's home screen.
 * While Android hasn't given RossDesk access to all files, it says so first, with the button that asks.
 */
@Composable
fun SignInScreen(
    filesMissing: Boolean,
    onAllowFiles: () -> Unit,
    onSignIn: () -> Unit,
    onSettings: () -> Unit,
    onBack: () -> Unit,
) {
    val context = LocalContext.current
    var user by remember { mutableStateOf(RossSignIn.user(context)) }
    var desktop by remember { mutableStateOf(RossSignIn.desktop(context)) }
    var showAtStart by remember { mutableStateOf(RossSignIn.showAtStart(context)) }
    var windowButtons by remember { mutableStateOf(RossSignIn.windowButtons(context)) }
    var textSize by remember { mutableStateOf(RossSignIn.textSize(context)) }
    var password by remember { mutableStateOf("") }
    var problem by remember { mutableStateOf<String?>(null) }
    var settingPassword by remember { mutableStateOf(false) }
    var needsPassword by remember { mutableStateOf(RossSignIn.hasPassword(context)) }
    // build 50: "Remember the password on this tablet" - then Enter alone signs in
    var remembered by remember { mutableStateOf(RossSignIn.passwordRemembered(context)) }
    var rememberTick by remember { mutableStateOf(remembered) }
    // a desktop double-tapped that isn't installed yet: (its value, its name), while the question is up
    var installAsk by remember { mutableStateOf<Pair<String, String>?>(null) }

    fun passwordOk(): Boolean =
        !needsPassword || (remembered && password.isEmpty()) || RossSignIn.checkPassword(context, password)

    fun signIn() {
        val name = user.trim()
        when {
            !RossSignIn.validName(name) -> problem = "A name is lower-case letters, digits, - and _, starting with a letter."
            !passwordOk() -> { problem = "That password isn't right."; password = "" }
            else -> {
                if (needsPassword) RossSignIn.setPasswordRemembered(context, rememberTick)
                RossSignIn.save(context, name, desktop, showAtStart); onSignIn()
            }
        }
    }

    // Enter (on a keyboard) signs in from anywhere on the screen, once the desktop is chosen
    val keys = remember { FocusRequester() }
    Dialog(onDismissRequest = onBack, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        LaunchedEffect(Unit) { runCatching { keys.requestFocus() } }
        BoxWithConstraints(
            Modifier.fillMaxSize()
                .onPreviewKeyEvent { event ->
                    val enter = event.key == Key.Enter || event.key == Key.NumPadEnter
                    if (enter && event.type == KeyEventType.KeyUp && !settingPassword) { signIn(); true }
                    else enter && !settingPassword
                }
                .focusRequester(keys)
                .focusable().background(Brush.verticalGradient(listOf(Color(0xFF0B1424), Color(0xFF13284A)))),
            contentAlignment = Alignment.Center,
        ) {
            // Side by side when there's room (a tablet held sideways), one above the other otherwise
            val wide = maxWidth >= 820.dp && maxWidth > maxHeight
            val left: @Composable (Modifier) -> Unit = { mod ->
                Panel(mod) {
                    Text("RossDesk", color = Ink, fontSize = 28.sp, fontWeight = FontWeight.SemiBold)
                    Text(if (settingPassword) "Set a password" else "Sign in to the Linux desktop", color = Muted, fontSize = 14.sp)
                    if (settingPassword) {
                        PasswordSetter(onDone = {
                            settingPassword = false; problem = null; password = ""
                            needsPassword = RossSignIn.hasPassword(context)
                            remembered = RossSignIn.passwordRemembered(context); rememberTick = remembered
                        })
                        return@Panel
                    }
                    if (filesMissing) {
                        Column(
                            Modifier.fillMaxWidth().background(Color(0xFF3A2A12), RoundedCornerShape(12.dp))
                                .border(1.dp, Color(0xFFE0A030), RoundedCornerShape(12.dp)).padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text("Linux can't see your files yet", color = Ink, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                            Text("Allow RossDesk to manage all files, so the desktop can open your tablet's folders and SD card.",
                                color = Muted, fontSize = 13.sp)
                            Button(
                                onClick = onAllowFiles, modifier = Modifier.fillMaxWidth().height(44.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE0A030), contentColor = Color(0xFF1A1206)),
                                shape = RoundedCornerShape(10.dp),
                            ) { Text("Allow access to files", fontSize = 15.sp) }
                        }
                    }
                    Labelled("Name") {
                        OutlinedTextField(
                            value = user, onValueChange = { user = it.lowercase(); problem = null }, singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Ascii, imeAction = if (needsPassword) ImeAction.Next else ImeAction.Done),
                            keyboardActions = KeyboardActions(onDone = { signIn() }),
                            colors = fieldColors(), modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (needsPassword) {
                        Labelled("Password") {
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier.fillMaxWidth()) {
                                OutlinedTextField(
                                    value = password, onValueChange = { password = it; problem = null }, singleLine = true,
                                    visualTransformation = PasswordVisualTransformation(),
                                    placeholder = if (remembered) ({ Text("Remembered", color = Muted) }) else null,
                                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                                    keyboardActions = KeyboardActions(onDone = { signIn() }),
                                    colors = fieldColors(), modifier = Modifier.weight(1f),
                                )
                                // Enter, right beside the password
                                Button(
                                    onClick = { signIn() }, modifier = Modifier.width(60.dp).height(54.dp),
                                    colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
                                    shape = RoundedCornerShape(10.dp), contentPadding = PaddingValues(0.dp),
                                ) { Text("\u279C", fontSize = 22.sp) }
                            }
                        }
                        Tick(rememberTick, "Remember the password on this tablet",
                            "Then Enter is all you need. Changing the password forgets it.") {
                            rememberTick = it
                            if (!it) { remembered = false; RossSignIn.setPasswordRemembered(context, false) }
                        }
                        HorizontalDivider(color = Line)
                    }
                    Tick(showAtStart, "Show this screen when RossDesk opens") { showAtStart = it }
                    Tick(windowButtons, "Keep the window buttons", "Minimise, maximise and windowed, when RossDesk is in a window") {
                        windowButtons = it; RossSignIn.setWindowButtons(context, it)
                    }
                    problem?.let { Text(it, color = Problem, fontSize = 14.sp) }
                    Spacer(Modifier.weight(1f, fill = false))
                    Row(horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                        TextButton(onClick = onSettings) { Text("Settings", color = Muted) }
                        TextButton(onClick = {
                            if (needsPassword && !remembered && !RossSignIn.checkPassword(context, password)) {
                                problem = "Type the current password first, then tap Change password."
                            } else { settingPassword = true; problem = null }
                        }) { Text(if (needsPassword) "Change password" else "Set a password", color = Muted) }
                    }
                }
            }
            val right: @Composable (Modifier) -> Unit = { mod ->
                Panel(mod) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("Choose your desktop", color = Ink, fontSize = 15.sp)
                        Text("Build " + com.droiddeck.launcher.BuildConfig.ROSSDESK_BUILD, color = Muted, fontSize = 12.sp)
                    }
                    Group("Desktop") {
                        val all = listOf(
                            Triple(RossSignIn.PLASMA, "KDE Plasma", "Full desktop"),
                            Triple(RossSignIn.LXQT, "LXQt", "Light and quick"),
                            Triple(RossSignIn.MATE, "MATE (X11)", "Classic and fast"),
                            Triple(RossSignIn.XFCE, "Xfce (X11)", "Light, as Xubuntu"),
                            Triple(RossSignIn.CINNAMON, "Cinnamon (X11)", "As Linux Mint"),
                            Triple(RossSignIn.ICEWM, "IceWM (X11)", "Very fast and plain"),
                        )
                        for (row in all.chunked(3)) {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                                for ((value, title, note) in row) {
                                    // a double tap starts it at once (asking first if it isn't installed yet)
                                    DesktopChoice(title, note, desktop == value, Modifier.weight(1f),
                                        onDoubleClick = {
                                            desktop = value
                                            if (RossSignIn.installed(context, value)) signIn() else installAsk = value to title
                                        }) { desktop = value }
                                }
                                repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
                            }
                        }
                    }
                    if (RossSignIn.isX11(desktop)) Group("Text size") {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                            for ((value, label) in listOf(
                                RossSignIn.TEXT_DESKTOP to ("As set" to "In the desktop"),
                                RossSignIn.TEXT_LARGE to ("Large" to "120 dpi"),
                                RossSignIn.TEXT_XLARGE to ("Extra large" to "144 dpi"),
                            )) {
                                DesktopChoice(label.first, label.second, textSize == value, Modifier.weight(1f)) {
                                    textSize = value; RossSignIn.setTextSize(context, value)
                                }
                            }
                        }
                    }
                    // Enter, centred below the desktops
                    Box(Modifier.fillMaxWidth().padding(top = 6.dp), contentAlignment = Alignment.Center) {
                        Button(
                            onClick = { signIn() }, modifier = Modifier.width(300.dp).height(54.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
                            shape = RoundedCornerShape(12.dp),
                        ) { Text("Enter  \u279C", fontSize = 18.sp) }
                    }
                }
            }
            installAsk?.let { (value, name) ->
                AlertDialog(
                    onDismissRequest = { installAsk = null },
                    containerColor = Color(0xFF13233D), titleContentColor = Ink, textContentColor = Muted,
                    title = { Text("Install $name?") },
                    text = { Text("$name isn't installed yet. RossDesk can download and install it now; it takes a few minutes and needs the internet. " +
                        if (value == RossSignIn.LXQT) "This time KDE Plasma opens with the installer in a window; LXQt starts from next time."
                        else "It starts as soon as it's ready.") },
                    confirmButton = { TextButton(onClick = { installAsk = null; signIn() }) { Text("Install", color = Accent) } },
                    dismissButton = { TextButton(onClick = { installAsk = null }) { Text("Not now", color = Muted) } },
                )
            }
            if (wide) {
                Column(Modifier.widthIn(max = 1100.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(24.dp)) {
                    // both panels as tall as the taller
                    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Max), horizontalArrangement = Arrangement.spacedBy(24.dp)) {
                        left(Modifier.weight(0.42f).fillMaxHeight())
                        right(Modifier.weight(0.58f).fillMaxHeight())
                    }
                }
            } else {
                Column(
                    Modifier.widthIn(max = 600.dp).fillMaxWidth().padding(20.dp).verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(18.dp),
                ) {
                    left(Modifier.fillMaxWidth())
                    right(Modifier.fillMaxWidth())
                }
            }
        }
    }
}

/** One of the two framed panels. */
@Composable
private fun Panel(modifier: Modifier, content: @Composable ColumnScope.() -> Unit) {
    val shape = RoundedCornerShape(16.dp)
    Column(
        modifier.background(Color(0xB80F1B2E), shape).border(1.5.dp, Color(0xFF3A5074), shape)
            .padding(horizontal = 24.dp, vertical = 22.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content,
    )
}

/** A set of choices inside a thin outline, its name set into the line. */
@Composable
private fun Group(label: String, content: @Composable ColumnScope.() -> Unit) {
    Box(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Column(
            Modifier.fillMaxWidth().border(1.dp, Line, RoundedCornerShape(12.dp)).padding(start = 12.dp, end = 12.dp, top = 16.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            content = content,
        )
        Text(label, color = Muted, fontSize = 13.sp,
            modifier = Modifier.offset(x = 12.dp, y = (-9).dp).background(Color(0xFF111F36)).padding(horizontal = 6.dp))
    }
}

@Composable
private fun Tick(checked: Boolean, title: String, note: String? = null, onChange: (Boolean) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().clickable { onChange(!checked) }) {
        Checkbox(checked = checked, onCheckedChange = onChange,
            colors = CheckboxDefaults.colors(checkedColor = Accent, uncheckedColor = Muted))
        Column {
            Text(title, color = Ink, fontSize = 15.sp)
            if (note != null) Text(note, color = Muted, fontSize = 12.sp)
        }
    }
}

@Composable
private fun PasswordSetter(onDone: () -> Unit) {
    val context = LocalContext.current
    var first by remember { mutableStateOf("") }
    var second by remember { mutableStateOf("") }
    var problem by remember { mutableStateOf<String?>(null) }
    Text("It guards this screen only. Leave both empty to have no password.", color = Muted, fontSize = 14.sp)
    Labelled("New password") {
        OutlinedTextField(value = first, onValueChange = { first = it; problem = null }, singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Next),
            colors = fieldColors(), modifier = Modifier.fillMaxWidth())
    }
    Labelled("Again") {
        OutlinedTextField(value = second, onValueChange = { second = it; problem = null }, singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            colors = fieldColors(), modifier = Modifier.fillMaxWidth())
    }
    problem?.let { Text(it, color = Problem, fontSize = 15.sp) }
    Button(
        onClick = {
            if (first != second) problem = "The two don't match." else { RossSignIn.setPassword(context, first); onDone() }
        },
        modifier = Modifier.fillMaxWidth().height(54.dp),
        colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
        shape = RoundedCornerShape(12.dp),
    ) { Text(if (first.isEmpty() && second.isEmpty()) "No password" else "Save password", fontSize = 18.sp) }
    TextButton(onClick = onDone) { Text("Cancel", color = Muted) }
}

@Composable
private fun Labelled(label: String, content: @Composable () -> Unit) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label, color = Muted, fontSize = 14.sp)
        content()
    }
}

@Composable
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
private fun DesktopChoice(
    title: String, note: String, selected: Boolean, modifier: Modifier,
    onDoubleClick: (() -> Unit)? = null, onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(10.dp)
    Column(
        modifier
            .background(if (selected) Accent.copy(alpha = 0.22f) else Field, shape)
            .border(2.dp, if (selected) Accent else Color(0xFF2A3B57), shape)
            .then(if (onDoubleClick != null) Modifier.combinedClickable(onClick = onClick, onDoubleClick = onDoubleClick)
                else Modifier.clickable(onClick = onClick))
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        Text(title, color = Ink, fontSize = 15.sp, fontWeight = FontWeight.Medium)
        Text(note, color = Muted, fontSize = 12.sp)
    }
}

@Composable
private fun fieldColors() = OutlinedTextFieldDefaults.colors(
    focusedTextColor = Ink, unfocusedTextColor = Ink, cursorColor = Accent,
    focusedBorderColor = Accent, unfocusedBorderColor = Color(0xFF2A3B57),
    focusedContainerColor = Field, unfocusedContainerColor = Field,
)
