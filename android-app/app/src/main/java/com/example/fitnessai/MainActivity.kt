package com.example.fitnessai

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DarkMode
import androidx.compose.material.icons.filled.LightMode
import androidx.compose.material.icons.filled.Send
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.viewmodel.compose.viewModel
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        setContent {
            var isDarkMode by remember { mutableStateOf(true) }

            val colorScheme= if (isDarkMode) darkColorScheme(
                background =Color.Black,
                onBackground = Color.White
            ) else lightColorScheme(
                background= Color.White,
                onBackground = Color.Black
            )

            MaterialTheme(colorScheme=colorScheme) {
                Surface(modifier=Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                    FitnessChatScreen(isDarkMode= isDarkMode, onThemeToggle = { isDarkMode = !isDarkMode })
                }
            }
        }
    }
}

@Composable
fun FitnessChatScreen(chatViewModel: ChatViewModel= viewModel(), isDarkMode: Boolean, onThemeToggle: () -> Unit) {
    val messages= chatViewModel.messages
    var inputText by remember { mutableStateOf("") }
    val listState =rememberLazyListState()

    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) {
            delay(100)
            listState.animateScrollToItem(messages.size-1)
        }
    }

    Column(modifier =Modifier.fillMaxSize().statusBarsPadding().padding(horizontal = 20.dp)) {
        Spacer(modifier =Modifier.height(20.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text= "Fitness AI",
                fontSize=28.sp,
                fontWeight =FontWeight.Bold,
                color =MaterialTheme.colorScheme.onBackground
            )

            CustomThemeSwitch(isDarkMode = isDarkMode ,onClick = onThemeToggle)
        }

        Spacer(modifier=Modifier.height(24.dp))

        LazyColumn(
            state= listState,
            modifier =Modifier.weight(1f).fillMaxWidth(),
            verticalArrangement= Arrangement.spacedBy(16.dp)
        ) {
            items(messages) { msg->ChatBubble(msg, isDarkMode) }
        }

        if (chatViewModel.isLoading) {
            LinearProgressIndicator(modifier= Modifier.fillMaxWidth().padding(vertical = 8.dp), color = Color.Gray)
        }

        Row(
            modifier =Modifier.fillMaxWidth().padding(vertical = 20.dp).navigationBarsPadding(),
            verticalAlignment= Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText=it },
                modifier=Modifier.weight(1f),
                placeholder= { Text("How can I help you?", color= Color.Gray) },
                shape=RoundedCornerShape(30.dp),
                colors=OutlinedTextFieldDefaults.colors(
                    focusedBorderColor= Color.Gray,
                    unfocusedBorderColor = Color.Gray
                )
            )

            Spacer(modifier= Modifier.width(12.dp))

            FloatingActionButton(
                onClick= {if (inputText.isNotBlank()) { chatViewModel.sendMessage(inputText); inputText = "" } },
                containerColor= if (isDarkMode) Color.White else Color.Black,
                contentColor= if (isDarkMode) Color.Black else Color.White,
                shape =CircleShape,
                modifier= Modifier.size(56.dp)
            ) {
                Icon(Icons.Default.Send, contentDescription = "Send")
            }
        }
    }
}

@Composable
fun CustomThemeSwitch(isDarkMode: Boolean , onClick: () -> Unit) {
    val offset by animateDpAsState(targetValue = if (isDarkMode) 36.dp else 4.dp, animationSpec = tween(300))
    val containerColor by animateColorAsState(targetValue = if (isDarkMode) Color(0xFF333333) else Color(0xFFE0E0E0))

    Box(
        modifier = Modifier
            .size(width= 72.dp, height = 38.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(containerColor)
            .clickable { onClick() },
        contentAlignment= Alignment.CenterStart
    ) {
        Box(
            modifier= Modifier
                .padding(start = offset)
                .size(30.dp)
                .clip(CircleShape)
                .background(if (isDarkMode) Color.Black else Color.White),
            contentAlignment= Alignment.Center
        ) {
            Icon(
                imageVector= if (isDarkMode) Icons.Default.DarkMode else Icons.Default.LightMode,
                contentDescription=null,
                modifier= Modifier.size(18.dp),
                tint=if (isDarkMode) Color.White else Color.Black
            )
        }
    }
}

@Composable
fun ChatBubble(message : ChatMessage, isDarkMode : Boolean) {
    val alignment=if (message.isFromUser) Alignment.End else Alignment.Start
    val bubbleColor= if (message.isFromUser) (if (isDarkMode) Color(0xFF1A1A1A) else Color(0xFFF0F0F0)) else Color.Transparent

    Column(modifier =Modifier.fillMaxWidth() , horizontalAlignment = alignment) {
        Surface(color=bubbleColor, shape = RoundedCornerShape(16.dp)) {
            Column(modifier= Modifier.padding(12.dp)) {
                Text(text =message.text, color = MaterialTheme.colorScheme.onBackground)

                if (!message.isFromUser && message.sources.isNotEmpty()) {
                    Spacer(modifier= Modifier.height(8.dp))
                    Box(modifier=Modifier.clip(RoundedCornerShape(8.dp)).background(if (isDarkMode) Color(0xFF121212) else Color(0xFFF5F5F5)).padding(8.dp)) {
                        Column {
                            Text("SOURCES" , fontSize = 10.sp, fontWeight = FontWeight.ExtraBold, color = Color.Gray)
                            Text(message.sources.joinToString(", ").uppercase(), fontSize = 11.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}