package com.example.fitnessai

import com.google.gson.annotations.SerializedName
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.POST

data class QuestionRequest(
    @SerializedName("prompt") val prompt : String
)

data class BotResponse(
    @SerializedName("answer") val answer: String?= null,
    @SerializedName("latency") val latency: Double? = null,
    @SerializedName("status") val status: String?= null,
    @SerializedName("mode") val mode: String? = null,
    @SerializedName("tool") val tool: String? =null,
    @SerializedName("sources") val sources: List<String>? = emptyList()
)

interface ApiService {
    @POST("/ask")
    suspend fun askQuestion(@Body request: QuestionRequest) : Response<BotResponse>
}