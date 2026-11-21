import { configureStore } from "@reduxjs/toolkit";
import chatReducer from "./slices/chatSlice";
import agentReducer from "./slices/agentSlice";
import blogReducer from "./slices/blogSlice";

export const store = configureStore({
  reducer: {
    chat: chatReducer,
    agent: agentReducer,
    blog: blogReducer,
  },
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
