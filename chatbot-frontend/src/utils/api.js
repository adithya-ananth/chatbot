import axios from 'axios';

// Default to the FastAPI backend used by this workspace.
// Supports legacy values like http://localhost:5000/api by stripping /api.
const rawApiBaseUrl = process.env.REACT_APP_API_URL || 'http://localhost:8000';
const API_BASE_URL = rawApiBaseUrl.replace(/\/?api\/?$/, '').replace(/\/$/, '');

// Create an axios instance with default config
const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 300000,
});

/**
 * Send a message to the chatbot API
 * @param {string} message - The user message
 * @returns {Promise<Object>} - Object containing response, status code, and success flag
 */
export const sendMessage = async (message) => {
  try {
    // Backward-compatible non-stream endpoint
    const response = await axiosInstance.post('/chat_sync', {
      question: message,
    });

    // Check for HTTP success and the custom status flag from api.py
    const isSuccess = response.status >= 200 && response.status < 300 && response.data.status === 'success';

    return {
      success: isSuccess,
      status: response.status,
      // Extract the response from the FastAPI payload
      data: response.data.response || 'I could not process your request.',
      message: isSuccess ? 'Message sent successfully' : 'Request processed with errors'
    };
  } catch (error) {
    console.error('API Error:', error);
    if (error.response) {
      // Handle specific HTTP error codes
      const status = error.response.status;
      let errorMessage = 'Server error occurred';

      switch (status) {
        case 400:
          errorMessage = 'Bad request - please check your input';
          break;
        case 401:
          errorMessage = 'Unauthorized - please check your credentials';
          break;
        case 403:
          errorMessage = 'Forbidden - access denied';
          break;
        case 404:
          errorMessage = 'API endpoint not found';
          break;
        case 429:
          errorMessage = 'Too many requests - please try again later';
          break;
        case 500:
          errorMessage = 'Internal server error';
          break;
        case 502:
          errorMessage = 'Bad gateway - server temporarily unavailable';
          break;
        case 503:
          errorMessage = 'Service unavailable - please try again later';
          break;
        default:
          errorMessage = error.response.data?.error || `HTTP ${status} error`;
      }

      return {
        success: false,
        status: status,
        data: null,
        message: errorMessage
      };
    } else if (error.request) {
      return {
        success: false,
        status: null,
        data: null,
        message: 'No response from server. Please check your connection.'
      };
    } else {
      return {
        success: false,
        status: null,
        data: null,
        message: 'Error setting up request'
      };
    }
  }
};

/**
 * Send a message to the chatbot API and stream token responses via SSE.
 * @param {string} message - The user message
 * @param {(chunk: string) => void} onToken - Callback invoked for each token chunk
 * @returns {Promise<Object>} - Object containing final response and status
 */
export const sendMessageStream = async (message, onToken) => {
  const fallbackToSync = async (fallbackReason, status = null) => {
    console.warn(`SSE unavailable (${fallbackReason}). Falling back to /chat_sync.`);

    const syncResponse = await sendMessage(message);

    if (syncResponse.success && syncResponse.data && onToken) {
      onToken(syncResponse.data);
    }

    return {
      ...syncResponse,
      status: syncResponse.status ?? status,
      message: syncResponse.success
        ? 'Stream unavailable; served by /chat_sync'
        : syncResponse.message,
    };
  };

  try {
    const response = await fetch(`${API_BASE_URL}/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ question: message }),
    });

    if (!response.ok) {
      return fallbackToSync(`HTTP ${response.status}`, response.status);
    }

    if (!response.body) {
      return fallbackToSync('no response body', response.status);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let finalResponse = '';

    const parseEventBlock = (block) => {
      const lines = block.split('\n');
      let eventName = 'message';
      const dataParts = [];

      lines.forEach((line) => {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataParts.push(line.slice(5).trim());
        }
      });

      return {
        event: eventName,
        data: dataParts.join('\n'),
      };
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        if (!block.trim()) continue;

        const evt = parseEventBlock(block);

        if (evt.event === 'token') {
          finalResponse += evt.data;
          if (onToken) onToken(evt.data);
        }

        if (evt.event === 'done') {
          try {
            const parsed = JSON.parse(evt.data);
            if (parsed.response) {
              finalResponse = parsed.response;
            }
          } catch (e) {
            // Ignore malformed done payload and keep accumulated response.
          }
        }

        if (evt.event === 'error') {
          try {
            const parsed = JSON.parse(evt.data);
            throw new Error(parsed.message || 'Streaming failed.');
          } catch (e) {
            throw new Error(e.message || 'Streaming failed.');
          }
        }
      }
    }

    return {
      success: true,
      status: response.status,
      data: finalResponse,
      message: 'Message streamed successfully',
    };
  } catch (error) {
    console.error('Stream API Error:', error);
    return fallbackToSync(error.message || 'stream failure');
  }
};

/**
 * Get chat history from backend
 * @returns {Promise<Object>} - Object containing history data, status code, and success flag
 */
export const getChatHistory = async () => {
  try {
    const response = await axiosInstance.get('/history');

    // Check for success status codes (2xx range)
    const isSuccess = response.status >= 200 && response.status < 300;

    return {
      success: isSuccess,
      status: response.status,
      data: response.data || [],
      message: isSuccess ? 'History retrieved successfully' : 'Failed to retrieve history'
    };
  } catch (error) {
    console.error('Error fetching history:', error);

    if (error.response) {
      const status = error.response.status;
      let errorMessage = 'Failed to fetch history';

      switch (status) {
        case 404:
          errorMessage = 'History endpoint not found';
          break;
        case 500:
          errorMessage = 'Server error while fetching history';
          break;
        default:
          errorMessage = `HTTP ${status} error fetching history`;
      }

      return {
        success: false,
        status: status,
        data: [],
        message: errorMessage
      };
    } else {
      return {
        success: false,
        status: null,
        data: [],
        message: 'Network error while fetching history'
      };
    }
  }
};

/**
 * Clear chat history on backend
 * @returns {Promise<Object>} - Object containing status code and success flag
 */
export const clearChatHistory = async () => {
  try {
    const response = await axiosInstance.delete('/history');

    // Check for success status codes (2xx range)
    const isSuccess = response.status >= 200 && response.status < 300;

    return {
      success: isSuccess,
      status: response.status,
      data: null,
      message: isSuccess ? 'History cleared successfully' : 'Failed to clear history'
    };
  } catch (error) {
    console.error('Error clearing history:', error);

    if (error.response) {
      const status = error.response.status;
      let errorMessage = 'Failed to clear history';

      switch (status) {
        case 404:
          errorMessage = 'History endpoint not found';
          break;
        case 500:
          errorMessage = 'Server error while clearing history';
          break;
        default:
          errorMessage = `HTTP ${status} error clearing history`;
      }

      return {
        success: false,
        status: status,
        data: null,
        message: errorMessage
      };
    } else {
      return {
        success: false,
        status: null,
        data: null,
        message: 'Network error while clearing history'
      };
    }
  }
};

/**
 * Get available languages from backend
 * @returns {Promise<Object>} - Object containing languages data, status code, and success flag
 */
export const getAvailableLanguages = async () => {
  try {
    const response = await axiosInstance.get('/languages');

    // Check for success status codes (2xx range)
    const isSuccess = response.status >= 200 && response.status < 300;

    return {
      success: isSuccess,
      status: response.status,
      data: response.data || ['en', 'es', 'fr', 'de', 'hi'],
      message: isSuccess ? 'Languages retrieved successfully' : 'Failed to retrieve languages'
    };
  } catch (error) {
    console.error('Error fetching languages:', error);

    if (error.response) {
      const status = error.response.status;
      let errorMessage = 'Failed to fetch languages';

      switch (status) {
        case 404:
          errorMessage = 'Languages endpoint not found';
          break;
        case 500:
          errorMessage = 'Server error while fetching languages';
          break;
        default:
          errorMessage = `HTTP ${status} error fetching languages`;
      }

      return {
        success: false,
        status: status,
        data: ['en', 'es', 'fr', 'de', 'hi'],
        message: errorMessage
      };
    } else {
      return {
        success: false,
        status: null,
        data: ['en', 'es', 'fr', 'de', 'hi'],
        message: 'Network error while fetching languages'
      };
    }
  }
};

export default axiosInstance;
