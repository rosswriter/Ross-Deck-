package com.droiddeck.launcher.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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

/**
 * RossDesk: the sign-in screen shown before the Linux desktop starts - the user's name, the password if one is set,
 * and KDE Plasma, LXQt, MATE, Xfce or Cinnamon. It fills the screen, like a desktop's login screen. [onSignIn] runs once the choices are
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
    val needsPassword = RossSignIn.hasPassword(context)

    fun signIn() {
        val name = user.trim()
        when {
            !RossSignIn.validName(name) -> problem = "A name is lower-case letters, digits, - and _, starting with a letter."
            needsPassword && !RossSignIn.checkPassword(context, password) -> { problem = "That password isn't right."; password = "" }
            else -> { RossSignIn.save(context, name, desktop, showAtStart); onSignIn() }
        }
    }

    // Enter (on a keyboard) signs in from anywhere on the screen, once the desktop is chosen
    val keys = remember { FocusRequester() }
    Dialog(onDismissRequest = onBack, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        LaunchedEffect(Unit) { runCatching { keys.requestFocus() } }
        Box(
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
            Column(
                Modifier.widthIn(max = 460.dp).fillMaxWidth().padding(28.dp).verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Text("RossDesk", color = Ink, fontSize = 34.sp, fontWeight = FontWeight.SemiBold)
                Text(if (settingPassword) "Set a password" else "Sign in to the Linux desktop", color = Muted, fontSize = 16.sp)
                Text("Build " + com.droiddeck.launcher.BuildConfig.ROSSDESK_BUILD, color = Muted, fontSize = 13.sp)
                Spacer(Modifier.height(6.dp))
                if (settingPassword) {
                    PasswordSetter(onDone = { settingPassword = false; problem = null })
                    return@Column
                }
                if (filesMissing) {
                    Column(
                        Modifier.fillMaxWidth().background(Color(0xFF3A2A12), RoundedCornerShape(12.dp))
                            .border(1.dp, Color(0xFFE0A030), RoundedCornerShape(12.dp)).padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Text("Linux can't see your files yet", color = Ink, fontSize = 16.sp, fontWeight = FontWeight.Medium)
                        Text("Allow RossDesk to manage all files, so the desktop can open your tablet's folders and SD card.",
                            color = Muted, fontSize = 14.sp)
                        Button(
                            onClick = onAllowFiles, modifier = Modifier.fillMaxWidth().height(48.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE0A030), contentColor = Color(0xFF1A1206)),
                            shape = RoundedCornerShape(10.dp),
                        ) { Text("Allow access to files", fontSize = 16.sp) }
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
                if (needsPassword) Labelled("Password") {
                    OutlinedTextField(
                        value = password, onValueChange = { password = it; problem = null }, singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { signIn() }),
                        colors = fieldColors(), modifier = Modifier.fillMaxWidth(),
                    )
                }
                Labelled("Desktop") {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                        DesktopChoice("KDE Plasma", "Full desktop", desktop == RossSignIn.PLASMA, Modifier.weight(1f)) { desktop = RossSignIn.PLASMA }
                        DesktopChoice("LXQt", "Light and quick", desktop == RossSignIn.LXQT, Modifier.weight(1f)) { desktop = RossSignIn.LXQT }
                    }
                    Spacer(Modifier.height(4.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                        DesktopChoice("MATE (X11)", "Classic and fast", desktop == RossSignIn.MATE, Modifier.weight(1f)) { desktop = RossSignIn.MATE }
                        DesktopChoice("Xfce (X11)", "Light, as Xubuntu", desktop == RossSignIn.XFCE, Modifier.weight(1f)) { desktop = RossSignIn.XFCE }
                    }
                    Spacer(Modifier.height(4.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                        DesktopChoice("Cinnamon (X11)", "As Linux Mint", desktop == RossSignIn.CINNAMON, Modifier.weight(1f)) { desktop = RossSignIn.CINNAMON }
                        Spacer(Modifier.weight(1f))
                    }
                }
                if (desktop == RossSignIn.MATE || desktop == RossSignIn.XFCE || desktop == RossSignIn.CINNAMON) Labelled("Text size") {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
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
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().clickable { showAtStart = !showAtStart }) {
                    Checkbox(checked = showAtStart, onCheckedChange = { showAtStart = it },
                        colors = CheckboxDefaults.colors(checkedColor = Accent, uncheckedColor = Muted))
                    Text("Show this screen when RossDesk opens", color = Ink, fontSize = 15.sp)
                }
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth().clickable {
                    windowButtons = !windowButtons; RossSignIn.setWindowButtons(context, windowButtons)
                }) {
                    Checkbox(checked = windowButtons, onCheckedChange = { windowButtons = it; RossSignIn.setWindowButtons(context, it) },
                        colors = CheckboxDefaults.colors(checkedColor = Accent, uncheckedColor = Muted))
                    Column {
                        Text("Keep the window buttons", color = Ink, fontSize = 15.sp)
                        Text("Minimise, maximise and windowed, when RossDesk is in a window", color = Muted, fontSize = 13.sp)
                    }
                }
                problem?.let { Text(it, color = Problem, fontSize = 15.sp) }
                Button(
                    onClick = { signIn() }, modifier = Modifier.fillMaxWidth().height(54.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = Accent, contentColor = Color.White),
                    shape = RoundedCornerShape(12.dp),
                ) { Text("Sign in", fontSize = 18.sp) }
                Row(horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                    TextButton(onClick = onSettings) { Text("Settings", color = Muted) }
                    TextButton(onClick = {
                        if (needsPassword && !RossSignIn.checkPassword(context, password)) {
                            problem = "Type the current password first, then tap Password."
                        } else { settingPassword = true; problem = null }
                    }) { Text(if (needsPassword) "Change password" else "Set a password", color = Muted) }
                }
            }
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
private fun DesktopChoice(title: String, note: String, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    Column(
        modifier
            .background(if (selected) Accent.copy(alpha = 0.22f) else Field, shape)
            .border(2.dp, if (selected) Accent else Color(0xFF2A3B57), shape)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Text(title, color = Ink, fontSize = 17.sp, fontWeight = FontWeight.Medium)
        Text(note, color = Muted, fontSize = 13.sp)
    }
}

@Composable
private fun fieldColors() = OutlinedTextFieldDefaults.colors(
    focusedTextColor = Ink, unfocusedTextColor = Ink, cursorColor = Accent,
    focusedBorderColor = Accent, unfocusedBorderColor = Color(0xFF2A3B57),
    focusedContainerColor = Field, unfocusedContainerColor = Field,
)
