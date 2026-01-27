package com.example.fitnessai

import android.util.Log
import androidx.compose.runtime.*
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

data class ChatMessage(
    val text: String ,
    val isFromUser: Boolean,
    val sources: List<String> = emptyList()
)

class ChatViewModel: ViewModel() {
    var messages=mutableStateListOf<ChatMessage>()
    var isLoading by mutableStateOf(false)

    private val client= OkHttpClient.Builder()
        .addInterceptor(HttpLoggingInterceptor().apply { level= HttpLoggingInterceptor.Level.BODY })
        .connectTimeout(60 , TimeUnit.SECONDS)
    .readTimeout(60, TimeUnit.SECONDS)
    .build()

    private val api =Retrofit.Builder()
        .baseUrl("http://10.0.2.2:8000/")
        .client(client)
        .addConverterFactory(GsonConverterFactory.create())
        .build()
        .create(ApiService::class.java)

    fun sendMessage(text: String){
        if (text.isBlank()) return
        messages.add(ChatMessage(text, true))
        isLoading =true

        viewModelScope.launch {
            try {
                val response =api.askQuestion(QuestionRequest(text))
                if (response.isSuccessful) {
                    val body= response.body()
                    messages.add(ChatMessage(
                        text = body?.answer ?: "No answer" ,
                        isFromUser = false,
                        sources = body?.sources ?: emptyList()
                    ))
                } else {
                    messages.add(ChatMessage("Server error: ${response.code()}", false))
                }
            } catch (e: Exception) {
                Log.e("API_ERROR", "Connection failed", e)
                messages.add(ChatMessage("Connection Error: ${e.localizedMessage}", false))
            } finally {
                isLoading = false
            }
        }
    }
}