import React, { useState, useEffect, useRef } from 'react';
import './App.css';
import ChatContainer from './components/ChatContainer';
import { saveToLocalStorage, loadFromLocalStorage } from './utils/localStorage';
import { sendMessageStream } from './utils/api';

function App() {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const chatEndRef = useRef(null);

  // Load messages from localStorage on mount
  useEffect(() => {
    const savedMessages = loadFromLocalStorage('chatMessages');
    
    if (savedMessages) setMessages(savedMessages);
  }, []);

  // Save messages to localStorage whenever they change
  useEffect(() => {
    saveToLocalStorage('chatMessages', messages);
  }, [messages]);

  // Auto-scroll to bottom
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSendMessage = async (userMessage) => {
    if (!userMessage.trim()) return;

    // Add user message to chat
    const newUserMessage = {
      id: Date.now(),
      text: userMessage,
      sender: 'user',
      timestamp: new Date().toLocaleTimeString()
    };

    const botMessageId = Date.now() + 1;
    const botPlaceholder = {
      id: botMessageId,
      text: '',
      sender: 'bot',
      timestamp: new Date().toLocaleTimeString()
    };

    setMessages(prev => [...prev, newUserMessage, botPlaceholder]);

    setLoading(true);

    try {
      const apiResponse = await sendMessageStream(userMessage, (chunk) => {
        setMessages((prev) => prev.map((message) => {
          if (message.id !== botMessageId) return message;

          return {
            ...message,
            text: `${message.text}${chunk}`,
          };
        }));
      });

      if (apiResponse.success) {
        if (!apiResponse.data) {
          setMessages((prev) => prev.map((message) => {
            if (message.id !== botMessageId) return message;
            return { ...message, text: 'I could not process your request.' };
          }));
        }
        console.log(`✅ API Success: ${apiResponse.status} - ${apiResponse.message}`);
      } else {
        const statusLabel = apiResponse.status ? ` (${apiResponse.status})` : '';
        const errorText = `❌ API Error${statusLabel}: ${apiResponse.message}`;

        setMessages((prev) => prev.map((message) => {
          if (message.id !== botMessageId) return message;
          return { ...message, text: errorText };
        }));

        console.error(`API Error: ${apiResponse.status} - ${apiResponse.message}`);
      }
    } catch (error) {
      setMessages((prev) => prev.map((message) => {
        if (message.id !== botMessageId) return message;
        return {
          ...message,
          text: 'Sorry, I could not process your request. Please try again.',
        };
      }));

      console.error('Error sending message:', error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app">
      {/* Animated Background Bubbles */}
      <div className="bubble-container">
        {[...Array(8)].map((_, i) => (
          <div key={i} className="bubble"></div>
        ))}
      </div>

      <div className="chatbot-container">
        {/* Header */}
        <div className="header">
          <h1>Institute ChatBot</h1>
        </div>

        {/* Chat Container */}
        <ChatContainer 
          messages={messages}
          loading={loading}
          language="en"
          chatEndRef={chatEndRef}
        />

        {/* Input Area */}
        <div className="input-area">
          <input 
            type="text" 
            id="user-input"
            className="user-input" 
            placeholder="Ask your question here..."
            onKeyPress={(e) => {
              if (e.key === 'Enter' && !loading) {
                handleSendMessage(e.target.value);
                e.target.value = '';
              }
            }}
            disabled={loading}
          />
          <button 
            className="send-btn"
            onClick={(e) => {
              const input = document.getElementById('user-input');
              if (!loading) {
                handleSendMessage(input.value);
                input.value = '';
              }
            }}
            disabled={loading}
          >
            {loading ? '⏳' : '📤'} Send
          </button>
        </div>
      </div>
    </div>
  );
}

export default App;
