import axios from "axios";

const notificationService = {

    getNotifications: async () => {

        const token = localStorage.getItem("token");

        return axios.get(
            "http://127.0.0.1:8000/api/notifications/",
            {
                headers: {
                    Authorization: `Bearer ${token}`
                }
            }
        );
    }
};

export default notificationService;